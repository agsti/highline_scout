"""Build Spain's river collections from MITECO's Tramos de ríos archive."""

from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import geopandas as gpd
from shapely import STRtree, force_2d, get_parts, segmentize, total_bounds
from shapely.geometry import (
    LineString,
    MultiLineString,
    MultiPoint,
    Point,
    box,
    mapping,
)
from shapely.ops import nearest_points, transform

from highliner.core import config
from highliner.core.geo import reproject_xy
from highliner.etls.collections.bathing import (
    BATHING_SOURCE,
    MAX_BATHING_DISTANCE_M,
    projected_sites,
)
from highliner.etls.collections.exposure import (
    RankedZone,
    collection_members,
    identify_zone,
    region_pairs,
    regional_collection,
    spaced_zones,
)
from highliner.etls.collections.models import Collection, CollectionZone
from highliner.etls.collections.names import river_names
from highliner.etls.collections.surface_water import (
    SURFACE_WATER_SOURCE,
    SurfaceWater,
    WaterPixel,
    load_surface_water,
)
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
    index: STRtree, names: list[str | None], spans: MultiLineString,
) -> RiverMatch | None:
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
) -> list[dict[str, Any]]:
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
    return features


def _nearby_bathing_site(
    index: STRtree, pairs: list[Candidate],
) -> tuple[int, float] | None:
    anchors = MultiPoint([(a.x, a.y) for p in pairs for a in (p.a, p.b)])
    indices, distances = index.query_nearest(
        anchors, max_distance=MAX_BATHING_DISTANCE_M, return_distance=True,
    )
    if distances.size:
        return int(min(indices)), float(distances[0])
    return None


@dataclass(frozen=True)
class SummerZone:
    ranked: RankedZone
    river: RiverMatch
    bathing: tuple[int, float] | None
    water: WaterPixel | None
    pair: Candidate
    water_distance_m: float | None

    def sort_key(self) -> tuple[bool, float, int, str]:
        # A metre of vertical terrain relief counts more than a metre in plan.
        terrain_cost = self.pair.exposure * 3 + self.pair.height_diff * 2
        if self.bathing is not None:
            return False, self.bathing[1] + terrain_cost, 0, self.ranked.zone_id
        assert self.water is not None and self.water_distance_m is not None
        persistence_cost = (12 - self.water.months) * 25 + (100 - self.water.occurrence)
        return (
            True, terrain_cost + self.water_distance_m + persistence_cost,
            -self.water.occurrence, self.ranked.zone_id,
        )


def _summer_match(
    group: tuple[Zone, list[Candidate]], crs: str,
    rivers: tuple[STRtree, list[str | None]], sites: STRtree, water: SurfaceWater,
) -> SummerZone | None:
    zone, pairs = group
    lines = [LineString(((p.a.x, p.a.y), (p.b.x, p.b.y))) for p in pairs]
    spans = MultiLineString(lines)
    river = _nearest_river(*rivers, spans)
    if river is None:
        return None

    river_line = rivers[0].geometries[river.index]
    _, reach = nearest_points(spans, river_line)
    pixel = water.near(reach, river_line)
    bathing = _nearby_bathing_site(sites, pairs)
    if pixel is None and bathing is None:
        return None
    # Compare terrain against the span nearest the water evidence. The
    # precomputed exposure describes relief below the anchors along that span.
    target = pixel.point if pixel else reach
    pair = min(
        zip(lines, pairs, strict=True), key=lambda entry: entry[0].distance(target),
    )[1]
    water_distance = None
    if pixel is not None:
        anchors = MultiPoint([(a.x, a.y) for a in (pair.a, pair.b)])
        water_distance = float(anchors.distance(pixel.point))
    return SummerZone(
        identify_zone(zone, crs), river, bathing, pixel, pair, water_distance,
    )


def build_rivers(region: Path) -> Collection | None:
    country = region.parent
    source = _river_source(country)
    if country.name != "spain" or not source.is_file():
        return None

    grid = read_grid(region)
    groups = group_zone_pairs(region_pairs(region, grid))
    if not groups:
        return regional_collection(region, grid, (), river_names(region))

    sites = projected_sites(source.parent, grid.crs)
    site_index = STRtree(sites.geometry)
    water = load_surface_water(source.parent / "surface-water", grid)
    rivers = _river_index(source, grid.crs, [zone for zone, _ in groups])
    matches = []
    for group in groups:
        match = _summer_match(group, grid.crs, rivers, site_index, water)
        if match is not None:
            matches.append(match)
    matches.sort(key=SummerZone.sort_key)
    selected = list(spaced_zones([match.ranked for match in matches]))
    members = collection_members(region, grid, selected)
    by_zone = {match.ranked.zone_id: match for match in matches}
    wgs84_sites = sites.to_crs(config.WGS84_CRS)
    for member in members:
        _add_water_context(
            member, by_zone[member.zone_id], wgs84_sites, grid.crs, rivers,
        )
    return regional_collection(region, grid, members, river_names(region))


def _add_water_context(
    member: CollectionZone, match: SummerZone, sites: gpd.GeoDataFrame, crs: str,
    river_index: tuple[STRtree, list[str | None]],
) -> None:
    river = match.river
    features = _river_features(river, match.ranked.zone, crs, *river_index)
    properties = member.feature["properties"]
    properties.update(
        river_distance_m=river.distance_m, intersects_river=river.distance_m == 0,
        river_name=river.name, river_source=SOURCE_CREDIT,
        water_span_exposure_m=match.pair.exposure,
        water_anchor_height_difference_m=match.pair.height_diff,
        related_features={"type": "FeatureCollection", "features": features},
    )
    if match.water is not None:
        pixel = match.water
        properties.update(
            water_occurrence=pixel.occurrence, water_months_2024=pixel.months,
            surface_water_distance_m=match.water_distance_m,
        )
        lon, lat = reproject_xy(
            pixel.point.x, pixel.point.y, src_crs=crs, dst_crs=config.WGS84_CRS,
        )
        features.append({
            "type": "Feature", "geometry": mapping(Point(lon, lat)),
            "properties": {"kind": "surface_water", "source": SURFACE_WATER_SOURCE},
        })
    if match.bathing is not None:
        index, distance = match.bathing
        site = sites.iloc[index]
        properties.update(
            bathing_site_name=site.bathingWaterName, bathing_distance_m=distance,
        )
        features.append({
            "type": "Feature", "geometry": mapping(site.geometry),
            "properties": {
                "kind": "bathing_site", "name": site.bathingWaterName,
                "source": BATHING_SOURCE,
            },
        })
