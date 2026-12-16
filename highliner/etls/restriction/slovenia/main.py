"""Slovenia's Natura 2000 and protected-area boundaries from GeoHub."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final

import geopandas as gpd
import pandas as pd
import requests

from highliner.core import config
from highliner.etls.restriction import shared

COUNTRY: Final[str] = "slovenia"
_BASE_URL = (
    "https://geohub.gov.si/ags/rest/services/DRSV/"
    "Zavarovana_in_varovana_obmocja_po_ZON/MapServer"
)
# The Slovenian Water Agency publishes the national Natura 2000 layer and
# separate polygon layers for locally and nationally designated protected areas.
_SOURCES = {
    "natura": (5667, "OBMOCJE,SKUPINA"),
    "local": (5660, "IME_ZNAMEN"),
    "national": (5661, "IME_ZNAMEN"),
}
_MAX_RECORDS = 2_000

SPECS = (
    shared.LayerBuildSpec("zepa", "natura", "OBMOCJE",
                          lambda props: props["SKUPINA"] == "SPA"),
    shared.LayerBuildSpec("zec", "natura", "OBMOCJE",
                          lambda props: props["SKUPINA"] == "SAC"),
    shared.LayerBuildSpec("enp", "protected", "IME_ZNAMEN", lambda _props: True),
)


def _download(source: str, dest: Path) -> None:
    layer_id, fields = _SOURCES[source]
    response = requests.get(
        f"{_BASE_URL}/{layer_id}/query",
        params={
            "f": "geojson",
            "where": "1=1",
            "outFields": fields,
            "outSR": "4326",
            "orderByFields": "OBJECTID",
        },
        timeout=120,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("type") != "FeatureCollection" or not payload.get("features"):
        raise ValueError(f"Slovenia GeoHub returned no features for {source}")
    if len(payload["features"]) >= _MAX_RECORDS:
        raise ValueError(f"Slovenia GeoHub reached its record limit for {source}")
    with TemporaryDirectory(dir=dest.parent) as directory:
        temporary = Path(directory) / dest.name
        temporary.write_bytes(response.content)
        temporary.replace(dest)


def download_sources(raw_dir: Path) -> None:
    """Download each GeoHub polygon layer once into the raw cache."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    for source in _SOURCES:
        path = raw_dir / f"geohub_{source}.geojson"
        if not path.exists():
            _download(source, path)


def _load_source(source: str, raw_dir: Path) -> gpd.GeoDataFrame:
    layers = ("local", "national") if source == "protected" else (source,)
    frames = []
    for layer in layers:
        frame = gpd.read_file(raw_dir / f"geohub_{layer}.geojson")
        if frame.crs is None:
            raise ValueError(f"Slovenia {layer} source has no CRS")
        frame = frame.to_crs("EPSG:4326")
        frame["geometry"] = frame.geometry.make_valid()
        frames.append(frame)
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs="EPSG:4326")


def main(argv: list[str] | None = None) -> None:
    """Build the Slovenia protection overlays."""
    parser = argparse.ArgumentParser(prog="highliner-etl-restriction-slovenia")
    parser.add_argument("--data-dir", type=Path, default=config.DATA_DIR)
    args = parser.parse_args(argv)
    restrictions_dir = args.data_dir / COUNTRY / "restrictions"
    raw_dir = restrictions_dir / "raw"
    download_sources(raw_dir)
    shared.write_layers(SPECS, lambda key: _load_source(key, raw_dir),
                        restrictions_dir)
