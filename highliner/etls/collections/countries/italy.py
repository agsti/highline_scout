"""Prepare the IGM DBSN Elemento Idrico network for Italy."""

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import geopandas as gpd
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

RIVER_CREDIT = "Istituto Geografico Militare, DBSN Elemento Idrico (ODbL 1.0)"
_WFS = "https://igmi.esercito.difesa.it/porta-magna/wfs/dbsn-simplex"
_PAGE_SIZE = 20_000
_PARAMS = {
    "service": "WFS",
    "version": "2.0.0",
    "request": "GetFeature",
    "typeNames": "dbsn:el_idr",
    "outputFormat": "application/vnd.geo+json",
    "propertyName": "globalid,el_idr_nom,el_idr_art,el_idr_liv,msGeometry",
    "sortBy": "globalid",
}


def _request_page(
    session: requests.Session, offset: int,
) -> list[dict[str, Any]]:
    response = session.get(
        _WFS, params={**_PARAMS, "count": str(_PAGE_SIZE), "startIndex": str(offset)},
        timeout=(15, 180),
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("type") != "FeatureCollection":
        raise ValueError(f"Unexpected IGM WFS response at offset {offset}")
    features: list[dict[str, Any]] = payload["features"]
    return features


def _normalize(features: list[dict[str, Any]]) -> gpd.GeoDataFrame:
    rows = gpd.GeoDataFrame.from_features(features, crs="EPSG:4258")
    # DBSN v3 uses bed states 01 and 02 for natural and regulated channels,
    # and level 02 for reaches not in underpasses.
    keep = (
        rows["el_idr_art"].isin(("01", "02")) & rows["el_idr_liv"].eq("02")
        & rows.geom_type.isin(("LineString", "MultiLineString"))
    )
    rivers = rows.loc[keep, ["globalid", "el_idr_nom", "geometry"]].rename(
        columns={"el_idr_nom": "name"},
    )
    rivers["name"] = rivers["name"].replace({"UNK": None, "": None})
    return rivers.to_crs("EPSG:4326")


def prepare(directory: Path) -> Path:
    """Download and cache the normalized IGM network."""
    output = directory / "igm-dbsn-rivers.parquet"
    if output.is_file():
        return output

    directory.mkdir(parents=True, exist_ok=True)
    offset = 0
    seen: set[str] = set()
    pages: list[gpd.GeoDataFrame] = []
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=Retry(
            total=4, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504),
        )))
        while features := _request_page(session, offset):
            ids = {feature["properties"]["globalid"] for feature in features}
            if ids & seen or len(ids) != len(features):
                raise ValueError(f"Repeated records in IGM WFS page at offset {offset}")
            seen.update(ids)
            pages.append(_normalize(features))
            offset += len(features)
    if not pages:
        raise ValueError("IGM WFS returned no river records")
    rivers = gpd.GeoDataFrame(pd.concat(pages, ignore_index=True), crs="EPSG:4326")
    if rivers.empty:
        raise ValueError("IGM WFS returned no natural surface river geometry")
    with TemporaryDirectory(dir=directory) as staging:
        pending = Path(staging) / output.name
        rivers[["name", "geometry"]].to_parquet(pending, index=False)
        pending.replace(output)
    return output
