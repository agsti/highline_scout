"""Build an exposure-ordered collection from one terrain region."""

import math
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from typing import Any

from pyproj import Transformer
from shapely import STRtree, normalize
from shapely.geometry import Polygon
from shapely.ops import transform

from highliner.core import config
from highliner.etls.collections.models import Collection, CollectionZone
from highliner.models.candidate import Candidate, PairFilter
from highliner.models.zone import Zone
from highliner.server.repositories import chunked_store, partition_cache
from highliner.server.router.serializers import zones_to_geojson
from highliner.server.services.zones import build_zones, dedup_candidates

SPACING_M = 1000
PAIR_FILTER = PairFilter(math.nextafter(70, math.inf), 300, 0, math.inf)


@dataclass(frozen=True)
class RankedZone:
    lonlat: Polygon
    zone: Zone
    zone_id: str


@lru_cache(maxsize=64)
def _transformer(source: str, target: str) -> Transformer:
    return Transformer.from_crs(source, target, always_xy=True)


def _project(polygon: Polygon, source: str, target: str) -> Polygon:
    return transform(_transformer(source, target).transform, polygon)


def _rank(zones: list[RankedZone]) -> Iterator[RankedZone]:
    ordered = sorted(zones, key=lambda zone: (-zone.zone.height_max, zone.zone_id))
    tree = STRtree([zone.zone.polygon for zone in ordered])
    selected: set[int] = set()
    for index, zone in enumerate(ordered):
        polygon = zone.zone.polygon
        nearby = tree.query(polygon, predicate="dwithin", distance=SPACING_M)
        if any(polygon.distance(ordered[i].zone.polygon) < SPACING_M
               for i in nearby if i in selected):
            continue
        selected.add(index)
        yield zone


def _feature(ranked: RankedZone, crs: str) -> dict[str, Any]:
    feature: dict[str, Any] = zones_to_geojson([ranked.zone], crs)["features"][0]
    center = ranked.lonlat.centroid
    feature["properties"]["center"] = [center.x, center.y]
    return feature


def build_exposure(region: Path) -> Collection:
    grid = chunked_store.read_grid(region)
    pairs: list[Candidate] = []
    for partition in sorted((region / "pairs").glob("q_*.parquet")):
        columns = partition_cache.pair_columns(partition)
        pairs.extend(columns.select(grid.bbox, PAIR_FILTER))

    ranked = []
    for zone in build_zones(dedup_candidates(pairs)):
        lonlat = _project(zone.polygon, grid.crs, config.WGS84_CRS)
        zone_id = sha256(normalize(lonlat).wkb).hexdigest()
        ranked.append(RankedZone(lonlat, zone, zone_id))

    members = tuple(
        CollectionZone(zone.zone_id, _feature(zone, grid.crs)) for zone in _rank(ranked)
    )
    if members:
        lon, lat = members[0].feature["properties"]["center"]
    else:
        west, south, east, north = grid.bbox
        lon, lat = _transformer(grid.crs, config.WGS84_CRS).transform(
            (west + east) / 2, (south + north) / 2,
        )
    return Collection(region.name, lon, lat, members)
