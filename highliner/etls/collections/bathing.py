"""Load Spain's inland bathing sites from the EEA's 2025 season layer."""

import json
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import geopandas as gpd
import requests

BATHING_SOURCE = (
    "https://marine.discomap.eea.europa.eu/arcgis/rest/services/"
    "BathingWater/BathingWater_Dyna_WM_2025/MapServer"
)
MAX_BATHING_DISTANCE_M = 750
_WATER_TYPES = {"River", "Lake"}
_CLASSIFICATIONS = {"Excellent", "Good", "Sufficient"}


def _download(destination: Path) -> None:
    sites: list[dict[str, Any]] = []
    offset = 0
    while True:
        response = requests.get(f"{BATHING_SOURCE}/3/query", params={
            "where": "countryCode='ES'",
            "outFields": (
                "bathingWaterIdentifier,bathingWaterName,bwWaterCategory,qualityStatus"
            ),
            "orderByFields": "OBJECTID",
            "resultOffset": str(offset),
            "outSR": "4326",
            "f": "geojson",
        }, timeout=30)
        response.raise_for_status()
        payload = response.json()
        features = payload.get("features")
        if payload.get("type") != "FeatureCollection" or not features:
            raise ValueError("Incomplete EEA bathing-water query result")
        sites.extend(
            feature for feature in features
            if feature["properties"]["bwWaterCategory"] in _WATER_TYPES
            and feature["properties"]["qualityStatus"] in _CLASSIFICATIONS
            and (feature.get("geometry") or {}).get("type") == "Point"
        )
        if not payload.get("properties", {}).get("exceededTransferLimit"):
            break
        offset += len(features)
    if not sites:
        raise ValueError("No classified inland bathing sites found in the EEA data")
    with TemporaryDirectory(dir=destination.parent) as directory:
        pending = Path(directory) / destination.name
        pending.write_text(json.dumps({"type": "FeatureCollection", "features": sites}))
        pending.replace(destination)


@lru_cache(maxsize=4)
def bathing_sites(source: Path, modified_ns: int) -> list[dict[str, Any]]:
    # Include the modification time in the cache key so replacing the file
    # updates subsequent builds in a long-lived process.
    del modified_ns
    with source.open() as file:
        features: list[dict[str, Any]] = json.load(file)["features"]
    return sorted(
        features, key=lambda site: site["properties"]["bathingWaterIdentifier"],
    )


def projected_sites(directory: Path, crs: str) -> gpd.GeoDataFrame:
    source = directory / "bathing-water-2025.geojson"
    if not source.is_file():
        _download(source)
    sites = bathing_sites(source, source.stat().st_mtime_ns)
    return gpd.GeoDataFrame.from_features(sites, crs="EPSG:4326").to_crs(crs)
