"""Prepare OS Open Rivers and DAERA River Segments for UK collections."""

from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import pandas as pd
import requests

RIVER_CREDIT = (
    "Contains OS data © Crown copyright and database right and DAERA River "
    "Segments data. Open Government Licence."
)
_OS = (
    "https://api.os.uk/downloads/v1/products/OpenRivers/downloads"
    "?area=GB&format=GeoPackage&redirect"
)
_DAERA = (
    "https://www.daera-ni.gov.uk/sites/default/files/publications/"
    "doe/riversegmentshp1.zip"
)


def _archive(directory: Path, scratch: Path, name: str, url: str) -> Path:
    archive = directory / name
    if not archive.is_file():
        pending = scratch / name
        with requests.get(url, stream=True, timeout=(15, 120)) as response:
            response.raise_for_status()
            with pending.open("wb") as file:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    file.write(chunk)
        pending.replace(archive)
    return archive.resolve()


def prepare(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / "river-lines.parquet"
    if output.is_file():
        return output

    with TemporaryDirectory(dir=directory) as temp:
        scratch = Path(temp)
        os_data = _archive(directory, scratch, "os-open-rivers.zip", _OS)
        daera = _archive(directory, scratch, "daera-river-segments.zip", _DAERA)
        britain = gpd.read_file(
            f"zip://{os_data}!Data/oprvrs_gb.gpkg",
            layer="watercourse_link",
            columns=["watercourse_name", "watercourse_name_alternative"],
        ).to_crs("EPSG:4326")
        ireland = gpd.read_file(
            f"zip://{daera}!ehsgis_EHS_RiverSegment.shp", columns=[],
        ).to_crs("EPSG:4326")
        britain["name"] = britain.watercourse_name.fillna(
            britain.watercourse_name_alternative,
        )
        ireland["name"] = None
        rivers = pd.concat([britain[["name", "geometry"]], ireland], ignore_index=True)
        lines = rivers.geom_type.isin(("LineString", "MultiLineString"))
        pending = scratch / output.name
        rivers.loc[lines].to_parquet(pending, index=False)
        pending.replace(output)
    return output
