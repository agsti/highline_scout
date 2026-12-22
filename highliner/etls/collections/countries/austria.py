"""Prepare the Austrian federal GGN INSPIRE watercourse layer."""

from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import requests

RIVER_CREDIT = "Gesamtgewässernetz des Bundes, BMLUK / Umweltbundesamt, CC BY 4.0"
_URL = "https://inspire.lfrz.gv.at/000801/ds/AT_WATERCOURSE_GDB.zip"


def prepare(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / "river-lines.parquet"
    if output.is_file():
        return output

    archive = directory / "at-watercourse.zip"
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
        reaches = gpd.read_file(
            f"zip://{archive.resolve()}!AT_WATERCOURSE_GDB.gdb",
            layer="WATERCOURSE",
            columns=["GEOGRAPHICALNAME"],
        )
        lines = reaches.geom_type.isin(("LineString", "MultiLineString"))
        normalized = reaches.loc[lines].rename(columns={"GEOGRAPHICALNAME": "name"})
        pending_output = scratch / output.name
        normalized.to_crs("EPSG:4326").to_parquet(pending_output, index=False)
        pending_output.replace(output)
    return output
