"""Build regional scouting collections with mapped river and water evidence."""

from dataclasses import dataclass
from functools import lru_cache, partial
from importlib import import_module
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import geopandas as gpd
import pyarrow.parquet as pq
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
    regional_collection,
    spaced_zones,
)
from highliner.etls.collections.models import Collection, CollectionZone
from highliner.etls.collections.names import river_names
from highliner.etls.collections.surface_water import (
    SURFACE_WATER_SOURCE,
    SurfaceWater,
    WaterPixel,
    WindowedSurfaceWater,
    load_surface_water,
)
from highliner.etls.collections.terrain import RegionTerrain
from highliner.models.candidate import Candidate
from highliner.models.zone import Zone

EEA_COUNTRIES = {
    "austria": "AT", "czechia": "CZ", "france": "FR", "ireland": "IE",
    "italy": "IT", "luxembourg": "LU", "malta": "MT", "netherlands": "NL",
    "poland": "PL", "slovenia": "SI", "spain": "ES",
}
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


@dataclass(frozen=True)
class RiverSource:
    path: Path
    credit: str
    bathing_code: str | None


def _load_source(country: Path) -> RiverSource | None:
    if country.name == "spain":
        path = _river_source(country)
        return RiverSource(path, SOURCE_CREDIT, "ES") if path.is_file() else None
    module = f"{__package__}.countries.{country.name}"
    try:
        adapter = import_module(module)
    except ModuleNotFoundError as exc:
        if exc.name != module:
            raise
        return None
    directory = country / "rivers"
    directory.mkdir(exist_ok=True)
    return RiverSource(
        adapter.prepare(directory), adapter.RIVER_CREDIT,
        EEA_COUNTRIES.get(country.name),
    )


@lru_cache(maxsize=2)
def _read_normalized(path: Path, modified_ns: int) -> gpd.GeoDataFrame:
    del modified_ns
    return gpd.read_parquet(path, columns=["geometry", "name"])


def _normalized_index(
    path: Path, crs: str, bounds: gpd.GeoSeries,
) -> tuple[STRtree, list[str | None]]:
    fields = pq.read_schema(path).names  # type: ignore[no-untyped-call]
    if "bbox" in fields:
        wgs_bounds = tuple(bounds.to_crs("EPSG:4326").total_bounds)
        rivers = gpd.read_parquet(path, columns=["geometry", "name"], bbox=wgs_bounds)
    else:
        rivers = _read_normalized(path, path.stat().st_mtime_ns)
    indices = rivers.sindex.query(bounds.to_crs(rivers.crs).iloc[0])
    selected = rivers.iloc[sorted(indices)]
    return STRtree(selected.geometry.to_crs(crs)), [
        _river_name(name) for name in selected["name"]
    ]


def _river_index(
    source: Path, crs: str, zones: list[Zone],
) -> tuple[STRtree, list[str | None]]:
    west, south, east, north = total_bounds([zone.polygon for zone in zones])
    margin = MAX_RIVER_DISTANCE_M
    bounds = box(west - margin, south - margin, east + margin, north + margin)
    # Densify the bounding box before GeoPandas projects it to the source CRS.
    bbox = gpd.GeoSeries([segmentize(bounds, 1000)], crs=crs)
    if source.suffix == ".parquet":
        return _normalized_index(source, crs, bbox)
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


def _reach_distances(
    index: STRtree, spans: MultiLineString, lines: list[LineString],
) -> tuple[Any, Any]:
    if len(lines) < 128:
        indices, distances = index.query_nearest(
            spans, max_distance=MAX_RIVER_DISTANCE_M, return_distance=True,
        )
        return indices, distances

    # For dense zones, search their individual spans. Using the full multiline
    # as a single tree query repeats a distance check over all its spans for
    # each river reach in the zone's envelope.
    west, south, east, north = spans.bounds
    margin = MAX_RIVER_DISTANCE_M
    reaches = index.query(
        box(west - margin, south - margin, east + margin, north + margin),
    )
    if not reaches.size:
        return reaches, reaches
    pairs, distances = STRtree(lines).query_nearest(
        index.geometries[reaches], max_distance=margin, return_distance=True,
        all_matches=False,
    )
    if not distances.size:
        return reaches[:0], distances
    best = distances == distances.min()
    return reaches[pairs[0, best]], distances[best]


def _nearest_river(
    index: STRtree, names: list[str | None], spans: MultiLineString,
    lines: list[LineString],
) -> RiverMatch | None:
    indices, distances = _reach_distances(index, spans, lines)
    if distances.size and distances[0] <= MAX_RIVER_DISTANCE_M:
        # Multiple segments can intersect the same span. Prefer a named one
        # and resolve ties independently of STRtree traversal order.
        i = min(indices, key=lambda i: (names[i] is None, names[i] or "", int(i)))
        return RiverMatch(float(distances[0]), names[i], int(i))
    return None


def _river_features(
    match: RiverMatch, zone: Zone, crs: str,
    river_index: tuple[STRtree, list[str | None]], credit: str,
) -> list[dict[str, Any]]:
    index, names = river_index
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
                        "kind": "river", "name": match.name, "source": credit,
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
    rivers: tuple[STRtree, list[str | None]], sites: STRtree,
    water: SurfaceWater | WindowedSurfaceWater,
) -> SummerZone | None:
    zone, pairs = group
    lines = [LineString(((p.a.x, p.a.y), (p.b.x, p.b.y))) for p in pairs]
    spans = MultiLineString(lines)
    river = _nearest_river(*rivers, spans, lines)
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


def _water_group_order(group: tuple[Zone, list[Candidate]]) -> tuple[int, int]:
    west, south, _, _ = group[0].polygon.bounds
    return int(west // 10_000), int(south // 10_000)


def build_rivers(terrain: RegionTerrain) -> Collection | None:
    region = terrain.path
    country = region.parent
    source = _load_source(country)
    if source is None:
        return None

    grid, groups = terrain.grid, terrain.groups
    if not groups:
        return regional_collection(region, grid, (), river_names(region))

    sites = projected_sites(source.path.parent, grid.crs, source.bathing_code)
    site_index = STRtree(sites.geometry)
    water = load_surface_water(source.path.parent / "surface-water", grid)
    rivers = _river_index(source.path, grid.crs, [zone for zone, _ in groups])
    if isinstance(water, WindowedSurfaceWater):
        groups = sorted(groups, key=_water_group_order)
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
            member, by_zone[member.zone_id], wgs84_sites, grid.crs,
            (rivers, source.credit),
        )
    return regional_collection(region, grid, members, river_names(region))


def _add_water_context(
    member: CollectionZone, match: SummerZone, sites: gpd.GeoDataFrame, crs: str,
    hydrography: tuple[tuple[STRtree, list[str | None]], str],
) -> None:
    river_index, credit = hydrography
    river = match.river
    features = _river_features(river, match.ranked.zone, crs, river_index, credit)
    properties = member.feature["properties"]
    properties.update(
        river_distance_m=river.distance_m, intersects_river=river.distance_m == 0,
        river_name=river.name, river_source=credit,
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
