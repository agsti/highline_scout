"""Environment and Climate Change Canada's protected and conserved areas."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final
from zipfile import ZipFile

import geopandas as gpd
import requests

from highliner.core import config
from highliner.etls.restriction import shared

COUNTRY: Final[str] = "canada"
_SOURCE_LAYER: Final[str] = "ProtectedConservedArea_2025"
_ARCHIVE: Final[str] = f"{_SOURCE_LAYER}.zip"
_CATALOGUE_FILE: Final[str] = "https://data-donnees.az.ec.gc.ca/api/file"
_CATALOGUE_PATH: Final[str] = (
    "/species/protectrestore/canadian-protected-conserved-areas-database/Databases/"
    f"{_ARCHIVE}"
)
_SPEC = shared.LayerBuildSpec("ca_protected", "cpcad", "NAME_E", lambda _: True)


def _download(path: Path) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with (
        requests.get(_CATALOGUE_FILE, params={"path": _CATALOGUE_PATH},
                     stream=True, timeout=(15, 120)) as response,
        TemporaryDirectory(dir=path.parent) as temp_dir,
    ):
        response.raise_for_status()
        temporary = Path(temp_dir) / path.name
        with temporary.open("wb") as stream:
            for block in response.iter_content(1024 * 1024):
                stream.write(block)
        temporary.rename(path)


def _load(path: Path) -> gpd.GeoDataFrame:
    with ZipFile(path) as archive:
        geodatabases = {
            folder
            for member in archive.namelist()
            for folder in Path(member).parents
            if folder.suffix.lower() == ".gdb"
        }
    if len(geodatabases) != 1:
        raise ValueError(f"Expected one CPCAD geodatabase in {path}")
    geodatabase = geodatabases.pop()
    frame = gpd.read_file(
        f"zip://{path.resolve()}!{geodatabase.as_posix()}",
        layer=_SOURCE_LAYER,
        columns=["NAME_E"],
    )
    if frame.empty:
        raise ValueError(f"CPCAD geodatabase contains no protected areas: {path}")
    # CPCAD groups many geographically separate polygons into one record.
    # Store them individually so a viewport returns only intersecting parts.
    return frame.to_crs("EPSG:4326").explode(ignore_index=True)


def main(argv: list[str] | None = None) -> None:
    """Download and transform Canada's current official CPCAD release."""
    parser = argparse.ArgumentParser(prog="highliner-etl-restriction-canada")
    parser.add_argument("--data-dir", type=Path, default=config.DATA_DIR)
    args = parser.parse_args(argv)
    restrictions_dir = args.data_dir / COUNTRY / "restrictions"
    path = restrictions_dir / "raw" / _ARCHIVE
    _download(path)
    layer = shared.build_layer(_load(path), _SPEC)
    invalid = ~layer.geometry.is_valid
    layer.loc[invalid, "geometry"] = layer.geometry[invalid].make_valid(
        method="structure", keep_collapsed=False,
    )
    layer.to_parquet(restrictions_dir / f"{_SPEC.id}.parquet")
