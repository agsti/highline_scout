"""Extract river and stream lines from Overture for precomputed grid bounds."""

from hashlib import sha256
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import geopandas as gpd
from rasterio.warp import transform_bounds

from highliner.server.repositories.chunked_store import read_grid

RELEASE = "2026-12-16.0"
RIVER_CREDIT = "Overture Maps Foundation / © OpenStreetMap contributors (ODbL)"
SOURCE = f"overturemaps-us-west-2/release/{RELEASE}/theme=base/type=water"
MARGIN_M = 250

# PyArrow’s dataset and filesystem APIs expose extension types at runtime.
ds = import_module("pyarrow.dataset")
fs = import_module("pyarrow.fs")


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


def _extract(bounds: list[tuple[float, float, float, float]]) -> gpd.GeoDataFrame:
    area = _window(bounds[0])
    for window in bounds[1:]:
        area |= _window(window)
    filesystem = fs.S3FileSystem(anonymous=True, region="us-west-2")
    dataset = ds.dataset(SOURCE, filesystem=filesystem, format="parquet")
    table = dataset.to_table(
        filter=area & ds.field("class").isin(["river", "stream"]),
        columns={"id": ds.field("id"), "name": ds.field("names", "primary"),
                 "geometry": ds.field("geometry")},
    ).sort_by("id")
    lines = gpd.GeoDataFrame(
        {"name": table["name"].to_pylist()},
        geometry=gpd.GeoSeries.from_wkb(table["geometry"].to_pylist(), crs="EPSG:4326"),
    )
    return lines[lines.geom_type.isin(["LineString", "MultiLineString"])]


def prepare(directory: Path) -> Path:
    bounds = country_bounds(directory)
    fingerprint = sha256(repr(bounds).encode()).hexdigest()[:16]
    output = directory / f"overture-{RELEASE}-{fingerprint}.parquet"
    if not output.is_file():
        with TemporaryDirectory(dir=directory) as temporary:
            pending = Path(temporary) / output.name
            _extract(bounds).to_parquet(pending, index=False, write_covering_bbox=True)
            pending.replace(output)
    return output
