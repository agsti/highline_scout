"""Prepare Luxembourg's official surface watercourses."""

from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import pandas as pd
import requests

RIVER_CREDIT = "Administration de la gestion de l’eau, Luxembourg (CC0)"
SOURCE_URL = (
    "https://download.data.public.lu/resources/cours-deau/"
    "20261211-160629/cours-deau.gpkg"
)
LAYERS = ("Primäre Gewässer", "Sekundäre Gewässer", "Temporär fliessende Bäche")


def _read_layer(source: Path, layer: str) -> gpd.GeoDataFrame:
    waterways = gpd.read_file(source, layer=layer)
    surface_lines = (
        waterways.geom_type.isin(("LineString", "MultiLineString"))
        & ~waterways.geometry.is_empty
        & waterways["Tuyaux"].ne("1")
    )
    lines = waterways.loc[surface_lines, ["geometry"]].copy()
    names = waterways.loc[surface_lines].get("FIRST_TOPO")
    lines["name"] = None if names is None else names.str.strip().replace("", None)
    return lines.to_crs("EPSG:4326")


def prepare(directory: Path) -> Path:
    """Download and normalize Luxembourg's Cours d'eau GeoPackage."""
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / "cours-deau-2026.parquet"
    if output.is_file():
        return output

    source = directory / "cours-deau-2026.gpkg"
    with TemporaryDirectory(dir=directory) as temporary:
        scratch = Path(temporary)
        if not source.is_file():
            pending = scratch / source.name
            with requests.get(SOURCE_URL, timeout=(15, 120)) as response:
                response.raise_for_status()
                pending.write_bytes(response.content)
            layers = [_read_layer(pending, layer) for layer in LAYERS]
            pending.replace(source)
        else:
            layers = [_read_layer(source, layer) for layer in LAYERS]
        lines = gpd.GeoDataFrame(pd.concat(layers, ignore_index=True))
        if lines.empty:
            raise ValueError("No surface watercourses in the Luxembourg GeoPackage")
        staged = scratch / output.name
        lines[["name", "geometry"]].to_parquet(staged, index=False)
        staged.replace(output)
    return output
