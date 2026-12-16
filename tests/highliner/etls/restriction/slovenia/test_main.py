"""Tests for Slovenia's protected-area adapter."""

from pathlib import Path

import geopandas as gpd
import pytest
import requests
from shapely.geometry import Polygon

from highliner.etls.restriction.slovenia import main as slovenia

_SQUARE = Polygon([(14.5, 46.0), (14.5, 46.1), (14.6, 46.1), (14.6, 46.0)])


def test_main_builds_separate_natura_layers_and_combines_protected_areas(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    restrictions = tmp_path / "slovenia" / "restrictions"
    raw = restrictions / "raw"
    raw.mkdir(parents=True)
    gpd.GeoDataFrame(
        {"OBMOCJE": ["Bird site", "Habitat site"], "SKUPINA": ["SPA", "SAC"]},
        geometry=[_SQUARE, _SQUARE],
        crs="EPSG:4326",
    ).to_crs("EPSG:3794").to_file(raw / "geohub_natura.geojson", driver="GeoJSON")
    # GeoHub can supply self-intersecting polygons. Both designations should
    # survive loading and produce valid WGS84 geometry in the combined layer.
    bow = Polygon([(14.5, 46.0), (14.6, 46.1), (14.6, 46.0), (14.5, 46.1)])
    for name in ("local", "national"):
        gpd.GeoDataFrame(
            {"IME_ZNAMEN": [name]}, geometry=[bow], crs="EPSG:4326",
        ).to_file(raw / f"geohub_{name}.geojson", driver="GeoJSON")

    def unexpected_download(*args: object, **kwargs: object) -> None:
        raise AssertionError("ETL should reuse the cached GeoHub inputs")

    monkeypatch.setattr(slovenia, "_download", unexpected_download)
    slovenia.main(["--data-dir", str(tmp_path)])

    for layer_id, expected in {
        "zepa": ["Bird site"], "zec": ["Habitat site"], "enp": ["local", "national"],
    }.items():
        frame = gpd.read_parquet(restrictions / f"{layer_id}.parquet")
        assert list(frame["name"]) == expected
        assert frame.crs.to_epsg() == 4326
        assert frame.geometry.is_valid.all()


def test_download_does_not_cache_an_arcgis_error(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    response = requests.Response()
    response.status_code = 200
    response._content = b'{"error":{"code": 400}}'
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: response)
    dest = tmp_path / "geohub_natura.geojson"

    with pytest.raises(ValueError, match="returned no features"):
        slovenia._download("natura", dest)

    assert not dest.exists()
