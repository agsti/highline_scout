"""Build UK National Site Network overlays from JNCC's GB and NI boundaries.

The SAC packages cover inshore sites. The Great Britain SPA package also
includes offshore areas. Boundaries are supplied under the UK Open Government
Licence v3.0 by JNCC and its country nature conservation bodies.
"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final
from zipfile import is_zipfile

import geopandas as gpd
import pandas as pd
import requests

from highliner.core import config
from highliner.etls.restriction import shared

COUNTRY: Final[str] = "united_kingdom"
_BASE_URL = "https://data.jncc.gov.uk/data"
_SOURCES = {
    "sac": (
        "52b4e00d-798e-4fbe-a6ca-2c5735ddf049/GB-SAC-OSGB36-20260331.zip",
        "e301ec47-a4e2-402f-8ffd-66a66558ba3e/NI-SAC-TM65-20180530.zip",
    ),
    "spa": (
        "20dbc9b4-ceac-4bf2-8763-4ae387fa88c4/GB-SPA-OSGB36-20260331.zip",
        "8b81cb32-c654-4cf0-b334-571bf523bbe3/NI-SPA-TM65-20171114.zip",
    ),
}
_SPECS = (
    shared.LayerBuildSpec("uk_spa", "spa", "SITENAME", lambda _: True),
    shared.LayerBuildSpec("uk_sac", "sac", "SITENAME", lambda _: True),
)


def _download(source: str, raw_dir: Path) -> Path:
    path = raw_dir / Path(source).name
    if is_zipfile(path):
        return path
    with (
        requests.get(f"{_BASE_URL}/{source}", stream=True,
                     timeout=(15, 120)) as response,
        TemporaryDirectory(dir=raw_dir) as directory,
    ):
        response.raise_for_status()
        temporary = Path(directory) / path.name
        with temporary.open("wb") as stream:
            for block in response.iter_content(1024 * 1024):
                stream.write(block)
        if not is_zipfile(temporary):
            raise ValueError(f"JNCC returned an invalid ZIP for {path.name}")
        temporary.replace(path)
    return path


def _load_source(kind: str, raw_dir: Path) -> gpd.GeoDataFrame:
    frames = []
    for source in _SOURCES[kind]:
        path = _download(source, raw_dir)
        frame = gpd.read_file(f"zip://{path.resolve()}", columns=["SITENAME"])
        if frame.empty:
            raise ValueError(f"JNCC archive contains no sites: {path.name}")
        frame = frame.to_crs("EPSG:4326")
        invalid = ~frame.geometry.is_valid
        frame.loc[invalid, "geometry"] = frame.geometry[invalid].make_valid(
            method="structure", keep_collapsed=False,
        )
        frames.append(frame)
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs="EPSG:4326")


def main(argv: list[str] | None = None) -> None:
    """Download and transform UK's JNCC designated-site boundaries."""
    parser = argparse.ArgumentParser(prog="highliner-etl-restriction-united-kingdom")
    parser.add_argument("--data-dir", type=Path, default=config.DATA_DIR)
    args = parser.parse_args(argv)
    restrictions_dir = args.data_dir / COUNTRY / "restrictions"
    raw_dir = restrictions_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    shared.write_layers(
        _SPECS, lambda kind: _load_source(kind, raw_dir), restrictions_dir,
    )
