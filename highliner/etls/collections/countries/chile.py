"""Prepare the BCN's national river and stream network for Chile."""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import geopandas as gpd
import requests

RIVER_CREDIT = "Sistema Integrado de Información Territorial, BCN de Chile"
SOURCE_URL = (
    "https://obtienearchivo.bcn.cl/obtienearchivo"
    "?id=repositorio%2F10221%2F10402%2F2%2FRed_Hidrografica.zip"
)
WATERCOURSES = {"río", "rio", "estero", "quebrada", "quebrada intermitente", "arroyo"}


def _download(destination: Path, scratch: Path) -> None:
    with requests.get(SOURCE_URL, stream=True, timeout=(15, 120)) as response:
        response.raise_for_status()
        with scratch.open("wb") as file:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                file.write(chunk)
    with ZipFile(scratch) as archive:
        if not any(name.lower().endswith(".shp") for name in archive.namelist()):
            raise ValueError("No shapefile in the BCN river archive")
    scratch.replace(destination)


def _watercourses(source: Path) -> gpd.GeoDataFrame:
    with ZipFile(source) as archive:
        layers = [name for name in archive.namelist() if name.lower().endswith(".shp")]
    if len(layers) != 1:
        raise ValueError(f"Expected one national river shapefile in {source}")
    rivers = gpd.read_file(f"zip://{source.resolve()}!{layers[0]}")
    columns = {column.lower(): column for column in rivers.columns}
    types = rivers[columns["dren_tipo"]].str.strip().str.casefold()
    lines = rivers.loc[
        types.isin(WATERCOURSES)
        & rivers.geom_type.isin(("LineString", "MultiLineString"))
        & ~rivers.geometry.is_empty
    ].copy()
    if lines.empty:
        raise ValueError("No natural watercourse lines in the BCN river data")
    lines["name"] = lines[columns["nombre"]].str.strip().replace("", None)
    return lines[["name", "geometry"]].to_crs("EPSG:4326")


def prepare(directory: Path) -> Path:
    """Download and normalize the national BCN river centerlines."""
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / "bcn-watercourses.parquet"
    if output.is_file():
        return output

    archive = directory / "bcn.zip"
    with TemporaryDirectory(dir=directory) as temporary:
        scratch = Path(temporary)
        if not archive.is_file():
            _download(archive, scratch / archive.name)
        staged = scratch / output.name
        _watercourses(archive).to_parquet(staged, index=False)
        staged.replace(output)
    return output
