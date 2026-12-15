"""Build Ireland's restriction overlays from NPWS designation boundaries.

The NPWS download page publishes separate shapefile archives for SACs, SPAs,
and designated Natural Heritage Areas. The Natura 2000 archives also contain
separate offshore or marine shapefiles, each with its own declared CRS.
"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final
from zipfile import ZipFile, is_zipfile

import geopandas as gpd
import pandas as pd
import requests

from highliner.core import config
from highliner.etls.restriction import shared

COUNTRY: Final[str] = "ireland"
_BASE_URL: Final[str] = "https://www.npws.ie/sites/default/files/files"
_ARCHIVES: Final[dict[str, str]] = {
    "sac": "SAC_ITM_2026_01.zip",
    "spa": "SPA_ITM_2026_02.zip",
    "nha": "NHA_ITM_2019_06(2).zip",
}
SPECS = (
    shared.LayerBuildSpec("zec", "sac", "SITE_NAME", lambda _props: True),
    shared.LayerBuildSpec("zepa", "spa", "SITE_NAME", lambda _props: True),
    shared.LayerBuildSpec("enp", "nha", "SITE_NAME", lambda _props: True),
)


def _download(path: Path) -> None:
    if is_zipfile(path):
        return
    with (
        requests.get(f"{_BASE_URL}/{path.name}", stream=True, timeout=120) as response,
        TemporaryDirectory(dir=path.parent) as directory,
    ):
        response.raise_for_status()
        temporary = Path(directory) / path.name
        with temporary.open("wb") as stream:
            for block in response.iter_content(1024 * 1024):
                stream.write(block)
        if not is_zipfile(temporary):
            raise ValueError(f"NPWS returned an invalid ZIP for {path.name}")
        temporary.replace(path)


def _load_source(source: str, raw_dir: Path) -> gpd.GeoDataFrame:
    path = raw_dir / _ARCHIVES[source]
    with ZipFile(path) as archive:
        members = [name for name in archive.namelist() if name.endswith(".shp")]
    if not members:
        raise ValueError(f"no shapefiles in {path}")
    frames = [
        gpd.read_file(f"zip://{path.resolve()}!{member}").to_crs("EPSG:4326")
        for member in members
    ]
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs="EPSG:4326")


def main(argv: list[str] | None = None) -> None:
    """Download and transform Ireland's NPWS protected-area boundaries."""
    parser = argparse.ArgumentParser(prog="highliner-etl-restriction-ireland")
    parser.add_argument("--data-dir", type=Path, default=config.DATA_DIR)
    args = parser.parse_args(argv)
    restrictions_dir = args.data_dir / COUNTRY / "restrictions"
    raw_dir = restrictions_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    for filename in _ARCHIVES.values():
        _download(raw_dir / filename)
    shared.write_layers(
        SPECS, lambda source: _load_source(source, raw_dir), restrictions_dir,
    )
