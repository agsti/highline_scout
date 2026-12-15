"""Build the US biodiversity overlay from the USGS PAD-US protection layer.

The national protection-status layer is based on the PAD-US Vector Analysis
File, which prioritizes overlapping designations. GAP status codes 1 and 2
identify areas managed primarily for biodiversity conservation.
"""
import argparse
import json
from itertools import count
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Final

import geopandas as gpd
import pandas as pd
import requests

from highliner.core import config
from highliner.etls.restriction import shared

COUNTRY: Final[str] = "united_states"
_SOURCE = (
    "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/"
    "PADUS_Protection_Status_by_GAP_Status_Code/FeatureServer/0/query"
)
_WHERE = "GAP_Sts IN ('1','2')"
_PAGE_SIZE = 1000
_SPEC = shared.LayerBuildSpec("us_protected", "padus", "Unit_Nm", lambda _: True)


def _query(params: dict[str, str | int | float]) -> dict[str, Any]:
    for attempt in range(3):
        try:
            response = requests.get(_SOURCE, params=params, timeout=(15, 120))
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
            if "error" in payload:
                raise ValueError(f"USGS PAD-US query failed: {payload['error']}")
            return payload
        except (requests.RequestException, ValueError):
            if attempt == 2:
                raise
    raise AssertionError("unreachable PAD-US retry state")


def _download_page(raw_dir: Path, offset: int) -> Path:
    path = raw_dir / f"padus_{offset:06d}.geojson"
    if path.is_file():
        return path
    payload = _query({
        "f": "geojson",
        "where": _WHERE,
        "outFields": "OBJECTID,Unit_Nm",
        "orderByFields": "OBJECTID",
        "resultOffset": offset,
        "resultRecordCount": _PAGE_SIZE,
        "outSR": 4326,
        "maxAllowableOffset": shared.SIMPLIFY_TOL_DEG / 2,
    })
    if payload.get("type") != "FeatureCollection":
        raise ValueError(f"Expected USGS GeoJSON feature collection at offset {offset}")
    transfer_limited = payload.get("properties", {}).get("exceededTransferLimit")
    if transfer_limited and len(payload["features"]) != _PAGE_SIZE:
        raise ValueError(f"Incomplete USGS PAD-US page at offset {offset}")
    with NamedTemporaryFile(mode="w", dir=raw_dir, delete=False) as temporary:
        json.dump(payload, temporary)
    Path(temporary.name).replace(path)
    return path


def _load(raw_dir: Path) -> gpd.GeoDataFrame:
    raw_dir.mkdir(parents=True, exist_ok=True)
    frames: list[gpd.GeoDataFrame] = []
    for offset in count(step=_PAGE_SIZE):
        page = gpd.read_file(_download_page(raw_dir, offset))
        if not page.empty:
            frames.append(page)
        if len(page) < _PAGE_SIZE:
            break
    if not frames:
        raise ValueError("USGS PAD-US returned no GAP status 1 or 2 areas")
    frame = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs="EPSG:4326")
    if not frame["OBJECTID"].is_unique:
        raise ValueError("USGS PAD-US returned duplicate object IDs")
    frame = frame.loc[frame.geometry.notna() & ~frame.geometry.is_empty].copy()
    frame.geometry = frame.geometry.make_valid(method="structure", keep_collapsed=False)
    return frame.loc[~frame.geometry.is_empty]


def main(argv: list[str] | None = None) -> None:
    """Download and transform USGS PAD-US biodiversity areas."""
    parser = argparse.ArgumentParser(prog="highliner-etl-restriction-united-states")
    parser.add_argument("--data-dir", type=Path, default=config.DATA_DIR)
    args = parser.parse_args(argv)
    restrictions_dir = args.data_dir / COUNTRY / "restrictions"
    shared.write_layers(
        (_SPEC,), lambda _: _load(restrictions_dir / "raw"), restrictions_dir,
    )
