"""Prepare the metropolitan France BD TOPAGE 2026 watercourses."""

from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import geopandas as gpd
import requests

RIVER_CREDIT = "BD TOPAGE® 2026, IGN and OFB (Licence Ouverte 2.0)"
SOURCE_URL = (
    "https://services.sandre.eaufrance.fr/telechargement/geo/ETH/BDTopage/"
    "2026/CoursEau/CoursEau_FXX-gpkg.zip"
)


def _download(destination: Path, scratch: Path) -> None:
    with requests.get(SOURCE_URL, stream=True, timeout=(15, 120)) as response:
        response.raise_for_status()
        with scratch.open("wb") as file:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                file.write(chunk)
    with ZipFile(scratch) as archive:
        if not any(name.lower().endswith(".gpkg") for name in archive.namelist()):
            raise ValueError("No GeoPackage in the BD TOPAGE 2026 archive")
    scratch.replace(destination)


def _read_watercourses(archive_path: Path, geopackage: Path) -> gpd.GeoDataFrame:
    with ZipFile(archive_path) as archive:
        members = [
            name for name in archive.namelist() if name.lower().endswith(".gpkg")
        ]
        if len(members) != 1:
            raise ValueError(f"Expected one GeoPackage in {archive_path}")
        with archive.open(members[0]) as source, geopackage.open("wb") as destination:
            copyfileobj(source, destination)
    return gpd.read_file(geopackage, columns=["TopoOH"])


def prepare(directory: Path) -> Path:
    """Download and normalize the official France river centerlines."""
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / "topage-2026.parquet"
    if output.is_file():
        return output

    archive = directory / "topage-2026.zip"
    with TemporaryDirectory(dir=directory) as temporary:
        scratch = Path(temporary)
        if not archive.is_file():
            _download(archive, scratch / archive.name)
        rivers = _read_watercourses(archive, scratch / "topage.gpkg")
        lines = rivers.loc[
            rivers.geom_type.isin(("LineString", "MultiLineString"))
            & ~rivers.geometry.is_empty
        ].copy()
        if lines.empty:
            raise ValueError("No river lines in the BD TOPAGE 2026 GeoPackage")
        lines["name"] = lines["TopoOH"].astype("string").str.strip().replace("", None)
        staged = scratch / output.name
        lines[["name", "geometry"]].to_crs("EPSG:4326").to_parquet(staged, index=False)
        staged.replace(output)
    return output
