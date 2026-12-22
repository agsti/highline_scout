"""Extract river and stream lines from Overture for precomputed grid bounds."""

import json
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from rasterio.warp import transform_bounds
from shapely import GeometryType, from_wkb, get_type_id, is_empty

from highliner.server.repositories.chunked_store import read_grid

RELEASE = "2026-12-16.0"
RIVER_CREDIT = "Overture Maps Foundation / © OpenStreetMap contributors (ODbL)"
SOURCE = f"overturemaps-us-west-2/release/{RELEASE}/theme=base/type=water"
MARGIN_M = 250

# PyArrow’s dataset and filesystem APIs expose extension types at runtime.
ds = import_module("pyarrow.dataset")
fs = import_module("pyarrow.fs")
pa = import_module("pyarrow")
pq = import_module("pyarrow.parquet")

_BBOX_FIELDS = ("xmin", "ymin", "xmax", "ymax")


def country_bounds(directory: Path) -> list[tuple[float, float, float, float]]:
    bounds = []
    for path in sorted(directory.parent.glob("*/grid.json")):
        grid = read_grid(path.parent)
        west, south, east, north = grid.bbox
        bounds.append(transform_bounds(
            grid.crs, "EPSG:4326",
            west - MARGIN_M, south - MARGIN_M, east + MARGIN_M, north + MARGIN_M,
        ))
    if not bounds:
        raise ValueError(f"No regional grids under {directory.parent}")
    return bounds


def _window(box: tuple[float, float, float, float]) -> Any:
    west, south, east, north = box
    latitudes = (
        (ds.field("bbox", "ymin") <= north) & (ds.field("bbox", "ymax") >= south)
    )
    left = ds.field("bbox", "xmax") >= west
    right = ds.field("bbox", "xmin") <= east
    return latitudes & ((left & right) if west <= east else (left | right))


def _output_schema() -> Any:
    geo = {
        "version": "1.1.0", "primary_column": "geometry",
        "columns": {"geometry": {
            "encoding": "WKB", "geometry_types": [],
            "covering": {"bbox": {name: ["bbox", name] for name in _BBOX_FIELDS}},
        }},
    }
    return pa.schema([
        ("name", pa.string()), ("geometry", pa.binary()),
        ("bbox", pa.struct([(name, pa.float64()) for name in _BBOX_FIELDS])),
    ], metadata={b"geo": json.dumps(geo).encode()})


def _line_batch(batch: Any, schema: Any) -> Any:
    geometry = from_wkb(batch["geometry"].to_numpy(zero_copy_only=False))
    kind = get_type_id(geometry)
    line_types = (
        (kind == GeometryType.LINESTRING) | (kind == GeometryType.MULTILINESTRING)
    )
    keep = line_types & ~is_empty(geometry)
    return batch.filter(keep).cast(schema)


def _extract(bounds: list[tuple[float, float, float, float]], output: Path) -> None:
    area = _window(bounds[0])
    for window in bounds[1:]:
        area |= _window(window)
    filesystem = fs.S3FileSystem(
        anonymous=True, region="us-west-2", connect_timeout=15, request_timeout=60,
        retry_strategy=fs.AwsStandardS3RetryStrategy(max_attempts=5),
    )
    dataset = ds.dataset(SOURCE, filesystem=filesystem, format="parquet")
    schema = _output_schema()
    terrestrial_water = area & ds.field("class").isin(["river", "stream"])
    columns = {
        "name": ds.field("names", "primary"), "geometry": ds.field("geometry"),
        "bbox": ds.field("bbox"),
    }
    with pq.ParquetWriter(output, schema) as writer:
        for fragment in sorted(dataset.get_fragments(), key=lambda item: item.path):
            batches = fragment.to_batches(
                schema=dataset.schema, columns=columns, filter=terrestrial_water,
                batch_size=65_536, batch_readahead=1, fragment_readahead=1,
            )
            for batch in batches:
                if batch.num_rows:
                    writer.write_batch(_line_batch(batch, schema))



def prepare(directory: Path) -> Path:
    bounds = country_bounds(directory)
    fingerprint = sha256(repr(bounds).encode()).hexdigest()[:16]
    output = directory / f"overture-{RELEASE}-{fingerprint}.parquet"
    if not output.is_file():
        with TemporaryDirectory(dir=directory) as temporary:
            pending = Path(temporary) / output.name
            _extract(bounds, pending)
            pending.replace(output)
    return output
