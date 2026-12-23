import json
from importlib import import_module
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from zipfile import ZipFile

import geopandas as gpd
import pytest
import requests
from shapely import LineString, Point

from highliner.etls.collections.countries import overture

LINE = LineString([(2, 41), (2.01, 41.01)])


@pytest.mark.parametrize(("country", "source", "names"), [
    ("austria", ("AT_WATERCOURSE_GDB.gdb/table", {"GEOGRAPHICALNAME": "River"}),
     ["River"]),
    ("chile", ("water.shp", {"DREN_TIPO": " Río ", "NOMBRE": " River "}), ["River"]),
    ("france", ("water.gpkg", {"TopoOH": " River "}), ["River"]),
    ("french_polynesia", ("nested/water.gdb/table", {"nom": "River"}), ["River"]),
    ("luxembourg", (None, {"FIRST_TOPO": " River ", "Tuyaux": "0"}), ["River"] * 3),
    ("united_kingdom", ("water.shp", {
        "watercourse_name": None, "watercourse_name_alternative": "River",
    }), ["River", None]),
])
def test_national_archive_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, country: str,
    source: tuple[str | None, dict[str, str | None]], names: list[str | None],
) -> None:
    member, fields = source
    adapter = import_module(f"highliner.etls.collections.countries.{country}")
    payload = BytesIO()
    if member:
        with ZipFile(payload, "w") as archive:
            archive.writestr(member, b"fixture")
    stream = _stub_download(monkeypatch, payload.getvalue())
    rows = gpd.GeoDataFrame(
        [fields, fields], geometry=[LINE, Point(2, 41)], crs=4326,
    ).to_crs(3857)
    read_file = Mock(return_value=rows)
    monkeypatch.setattr(gpd, "read_file", read_file)

    directory = tmp_path / "rivers"
    output = adapter.prepare(directory)
    normalized = gpd.read_parquet(output)
    assert normalized.crs.to_epsg() == 4326
    actual_names = normalized.name.astype(object).where(normalized.name.notna(), None)
    assert actual_names.tolist() == names
    assert all(geometry.equals_exact(LINE, 1e-8) for geometry in normalized.geometry)
    assert adapter.prepare(directory) == output
    assert stream.call_count == (2 if country == "united_kingdom" else 1)
    assert read_file.call_count == len(names)


def _stub_download(monkeypatch: pytest.MonkeyPatch, payload: bytes) -> Mock:
    def response(*args: object, **kwargs: object) -> requests.Response:
        result = requests.Response()
        result.status_code = 200
        result.raw = BytesIO(payload)
        return result

    download = Mock(side_effect=response)
    monkeypatch.setattr(requests, "get", download)
    return download


def test_poland_normalizes_downloaded_geoparquet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from highliner.etls.collections.countries import poland

    fixture = tmp_path / "source.parquet"
    gpd.GeoDataFrame(
        {"NAZWA": [" River ", "ignored"], "GEOM": [LINE, Point(2, 41)]},
        geometry="GEOM", crs=4326,
    ).to_crs(2180).to_parquet(fixture)
    download = _stub_download(monkeypatch, fixture.read_bytes())
    directory = tmp_path / "rivers"
    output = poland.prepare(directory)
    normalized = gpd.read_parquet(output)
    assert normalized.name.tolist() == ["River"]
    assert normalized.geometry.iloc[0].equals_exact(LINE, 1e-8)
    assert normalized.crs.to_epsg() == 4326
    assert poland.prepare(directory) == output
    download.assert_called_once()


def test_overture_extract_filters_and_caches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory = tmp_path / "rivers"
    directory.mkdir()
    with pytest.raises(ValueError, match="No regional grids"):
        overture.prepare(directory)
    for name in ("east", "west"):
        region = tmp_path / name
        region.mkdir()
        (region / "grid.json").write_text(json.dumps({
            "bbox": [210000, 5000000, 235000, 5100000],
            "chunk_m": 10000, "crs": "EPSG:3857",
        }))
    box = dict(zip(("xmin", "ymin", "xmax", "ymax"), LINE.bounds, strict=True))
    fixture = tmp_path / "water.parquet"
    overture.pq.write_table(overture.pa.table({
        "class": ["stream", "lake", "river"],
        "bbox": [box, box, box],
        "names": [{"primary": name} for name in ("Stream", "Lake", "Point")],
        "geometry": [LINE.wkb, LINE.wkb, Point(2, 41).wkb],
    }), fixture)
    local_dataset = overture.ds.dataset(fixture)
    dataset = Mock(return_value=local_dataset)
    monkeypatch.setattr(overture.ds, "dataset", dataset)
    monkeypatch.setattr(overture.fs, "S3FileSystem", Mock())
    output = overture.prepare(directory)
    assert overture.pq.ParquetFile(output).read()["name"].to_pylist() == ["Stream"]
    assert overture.prepare(directory) == output
    dataset.assert_called_once()
