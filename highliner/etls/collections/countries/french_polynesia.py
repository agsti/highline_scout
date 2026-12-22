"""Prepare the DAF BD TOPO natural watercourse layer for French Polynesia."""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import geopandas as gpd
import requests

RIVER_CREDIT = "DAF Polynésie française, BD TOPO Hydrographie, Licence Ouverte 2.0"
_URL = (
    "https://www.arcgis.com/sharing/rest/content/items/"
    "4b278e71fb25414a80e4b8d425d05b7a/data"
)


def _watercourse_database(archive: Path) -> str:
    with ZipFile(archive) as source:
        databases = {
            member.split(".gdb/", 1)[0] + ".gdb"
            for member in source.namelist()
            if ".gdb/" in member
        }
    if len(databases) != 1:
        raise ValueError(f"Expected one file geodatabase in {archive}")
    return next(iter(databases))


def prepare(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / "river-lines.parquet"
    if output.is_file():
        return output

    archive = directory / "pf-bd-topo.zip"
    with TemporaryDirectory(dir=directory) as temp:
        scratch = Path(temp)
        if not archive.is_file():
            pending = scratch / archive.name
            with requests.get(_URL, stream=True, timeout=(15, 120)) as response:
                response.raise_for_status()
                with pending.open("wb") as file:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        file.write(chunk)
            pending.replace(archive)
        database = _watercourse_database(archive)
        reaches = gpd.read_file(
            f"zip://{archive.resolve()}!{database}",
            layer="HYD_Troncon_eau",
            columns=["nom", "artificiel", "fictif"],
            where="artificiel = 0 AND fictif = 0",
            force_2d=True,
        ).to_crs("EPSG:4326")
        lines = reaches.geom_type.isin(("LineString", "MultiLineString"))
        pending_output = scratch / output.name
        normalized = reaches.loc[lines, ["nom", "geometry"]].rename(
            columns={"nom": "name"},
        )
        normalized.to_parquet(pending_output, index=False)
        pending_output.replace(output)
    return output
