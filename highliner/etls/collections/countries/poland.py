"""Prepare the GUGiK BDOT10k rivers and streams layer for Poland."""

from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import requests

RIVER_CREDIT = "GUGiK, Baza Danych Obiektów Topograficznych (BDOT10k)"
SOURCE_URL = (
    "https://opendata.geoportal.gov.pl/bdot10k/schemat2021/"
    "GeoParquet/OT_SWRS_L.parquet"
)


def _download(destination: Path, scratch: Path) -> None:
    with requests.get(SOURCE_URL, stream=True, timeout=(15, 120)) as response:
        response.raise_for_status()
        with scratch.open("wb") as file:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                file.write(chunk)
    scratch.replace(destination)


def prepare(directory: Path) -> Path:
    """Download and normalize the national BDOT10k river/stream GeoParquet."""
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / "bdot10k-watercourses.parquet"
    if output.is_file():
        return output

    source = directory / "bdot10k.parquet"
    with TemporaryDirectory(dir=directory) as temporary:
        scratch = Path(temporary)
        if not source.is_file():
            _download(source, scratch / source.name)
        rivers = gpd.read_parquet(source, columns=["NAZWA", "GEOM"])
        lines = rivers.loc[
            rivers.geom_type.isin(("LineString", "MultiLineString"))
            & ~rivers.geometry.is_empty
        ].copy()
        if lines.empty:
            raise ValueError("No line geometries in the BDOT10k river layer")
        lines = lines.rename_geometry("geometry").rename(columns={"NAZWA": "name"})
        lines["name"] = lines["name"].str.strip().replace("", None)
        staged = scratch / output.name
        lines.to_crs("EPSG:4326").to_parquet(staged, index=False)
        staged.replace(output)
    return output
