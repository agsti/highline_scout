"""Build Spain's river collections from MITECO's Tramos de ríos archive."""

from dataclasses import dataclass
from functools import partial
from pathlib import Path
from zipfile import ZipFile

import geopandas as gpd
from shapely import STRtree, force_2d, get_parts, segmentize, total_bounds
from shapely.geometry import MultiLineString, box, mapping
from shapely.ops import transform

from highliner.core import config
from highliner.core.geo import reproject_xy
from highliner.etls.collections.exposure import (
    RankedZone,
    collection_members,
    identify_zone,
    region_pairs,
    regional_collection,
    spaced_zones,
)
from highliner.etls.collections.models import Collection
from highliner.etls.collections.names import river_names
from highliner.models.candidate import Candidate
from highliner.models.zone import Zone
from highliner.server.repositories.chunked_store import read_grid
from highliner.server.services.zones import group_zone_pairs

MAX_RIVER_DISTANCE_M = 100
RIVER_OVERLAY_MARGIN_M = 10
SOURCE_CREDIT = "Fuente: Ministerio para la Transición Ecológica y el Reto Demográfico"


@dataclass(frozen=True)
class RiverMatch:
    distance_m: float
    name: str | None
    index: int


def _river_name(value: object) -> str | None:
    if isinstance(value, str):
        name = " ".join(value.split())
        if name and name.casefold() != "sin nombre":
            return name
    return None


def _river_source(country: Path) -> Path:
    return country / "rivers" / "riospfafs.zip"


def _river_index(
    source: Path, crs: str, zones: list[Zone],
) -> tuple[STRtree, list[str | None]]:
    west, south, east, north = total_bounds([zone.polygon for zone in zones])
    margin = MAX_RIVER_DISTANCE_M
    bounds = box(west - margin, south - margin, east + margin, north + margin)
    # Densify the bounding box before GeoPandas projects it to the source CRS.
    bbox = gpd.GeoSeries([segmentize(bounds, 1000)], crs=crs)
    with ZipFile(source) as archive:
        layers = sorted(name for name in archive.namelist()
                        if name.lower().endswith(".shp"))
    if not layers:
        raise ValueError(f"No shapefiles found in {source}")

    geometries = []
    names: list[str | None] = []
    for layer in layers:
        rivers = gpd.read_file(
            f"zip://{source.resolve()}!{layer}", bbox=bbox,
            columns=["Nom_Rio", "nom_rio", "NOM_RIO"],
        )
        is_line = rivers.geom_type.isin(("LineString", "MultiLineString"))
        lines = rivers.geometry[is_line]
        geometries.extend(lines.to_crs(crs))
        field = next((key for key in rivers.columns if key.lower() == "nom_rio"), None)
        values = rivers.loc[is_line, field] if field else [None] * len(lines)
        names.extend(_river_name(value) for value in values)
    return STRtree(geometries), names


def _nearest_river(
    index: STRtree, names: list[str | None], pairs: list[Candidate],
) -> RiverMatch | None:
    spans = MultiLineString([((p.a.x, p.a.y), (p.b.x, p.b.y)) for p in pairs])
    indices, distances = index.query_nearest(
        spans, max_distance=MAX_RIVER_DISTANCE_M,
        return_distance=True,
    )
    if distances.size and distances[0] <= MAX_RIVER_DISTANCE_M:
        # Multiple segments can intersect the same span. Prefer a named one
        # and resolve ties independently of STRtree traversal order.
        i = min(indices, key=lambda i: (names[i] is None, names[i] or "", int(i)))
        return RiverMatch(float(distances[0]), names[i], int(i))
    return None


def _river_features(
    match: RiverMatch, zone: Zone, crs: str, index: STRtree, names: list[str | None],
) -> dict[str, object]:
    footprint = zone.polygon.buffer(RIVER_OVERLAY_MARGIN_M)
    to_wgs84 = partial(reproject_xy, src_crs=crs, dst_crs=config.WGS84_CRS)
    features = []
    for i in sorted(index.query(footprint, predicate="intersects")):
        if i != match.index and (match.name is None or names[i] != match.name):
            continue
        clipped = force_2d(index.geometries[i]).intersection(footprint)
        for part in get_parts(clipped):
            if part.geom_type in ("LineString", "MultiLineString") and part.length:
                features.append({
                    "type": "Feature",
                    "geometry": mapping(transform(to_wgs84, part)),
                    "properties": {
                        "kind": "river", "name": match.name, "source": SOURCE_CREDIT,
                    },
                })
    return {"type": "FeatureCollection", "features": features}


def build_rivers(region: Path) -> Collection | None:
    country = region.parent
    source = _river_source(country)
    if country.name != "spain" or not source.is_file():
        return None

    grid = read_grid(region)
    groups = group_zone_pairs(region_pairs(region, grid))
    if not groups:
        return regional_collection(region, grid, (), river_names(region))

    rivers, names = _river_index(source, grid.crs, [zone for zone, _ in groups])
    ranked: list[RankedZone] = []
    matches: dict[str, RiverMatch] = {}
    for zone, pairs in groups:
        match = _nearest_river(rivers, names, pairs)
        if match is not None:
            identified = identify_zone(zone, grid.crs)
            ranked.append(identified)
            matches[identified.zone_id] = match

    ranked.sort(key=lambda zone: zone.zone_id)
    selected = list(spaced_zones(ranked))
    members = collection_members(region, grid, selected)
    for member, ranked_zone in zip(members, selected, strict=True):
        match = matches[ranked_zone.zone_id]
        member.feature["properties"].update(
            river_distance_m=match.distance_m, intersects_river=match.distance_m == 0,
            river_name=match.name,
            river_source=SOURCE_CREDIT,
            related_features=_river_features(
                match, ranked_zone.zone, grid.crs, rivers, names,
            ),
        )
    return regional_collection(region, grid, members, river_names(region))
