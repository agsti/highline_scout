"""Build an exposure-ordered collection from one terrain region."""

import math
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from itertools import combinations, islice
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
from pyproj import Transformer
from shapely import STRtree, normalize
from shapely.geometry import Polygon
from shapely.ops import transform

from highliner.core import config
from highliner.core.collections import EXPOSURE_ZONE_LIMIT
from highliner.core.restrictions import LAYERS
from highliner.etls.collections.models import Collection, CollectionZone
from highliner.etls.collections.names import exposure_names
from highliner.models.candidate import Candidate, PairFilter
from highliner.models.zone import Zone
from highliner.server.repositories import chunked_store, partition_cache
from highliner.server.repositories.chunked_store import Grid
from highliner.server.repositories.restrictions import load_layer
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


def spaced_zones(ordered: list[RankedZone]) -> Iterator[RankedZone]:
    """Keep the first eligible zone in each 1 km neighborhood."""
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


def _restriction_layers(country: Path, zones: list[RankedZone]) -> list[list[str]]:
    matches: list[list[str]] = [[] for _ in zones]
    if not zones:
        return matches
    polygons = [zone.lonlat for zone in zones]
    for layer_id in LAYERS:
        path = country / "restrictions" / f"{layer_id}.parquet"
        if path.is_file():
            index = load_layer(str(path)).sindex
            for zone_index in set(index.query(polygons, predicate="intersects")[0]):
                matches[zone_index].append(layer_id)
    return matches


def _feature(ranked: RankedZone, crs: str, restrictions: list[str]) -> dict[str, Any]:
    feature: dict[str, Any] = zones_to_geojson([ranked.zone], crs)["features"][0]
    center = ranked.lonlat.centroid
    feature["properties"]["center"] = [center.x, center.y]
    feature["properties"]["restriction_layers"] = restrictions
    return feature


def _iter_region_pairs(region: Path, grid: Grid) -> Iterator[Candidate]:
    for partition in sorted((region / "pairs").glob("q_*.parquet")):
        if not pq.read_metadata(partition).num_rows:  # type: ignore[no-untyped-call]
            continue
        columns = partition_cache.read_pair_columns(partition)
        yield from columns.select(grid.bbox, PAIR_FILTER)


def region_pairs(region: Path, grid: Grid) -> list[Candidate]:
    return dedup_candidates(_iter_region_pairs(region, grid))


def identify_zone(zone: Zone, crs: str) -> RankedZone:
    lonlat = _project(zone.polygon, crs, config.WGS84_CRS)
    return RankedZone(lonlat, zone, sha256(normalize(lonlat).wkb).hexdigest())


def collection_members(
    region: Path, grid: Grid, selected: list[RankedZone], *, limit: int | None = None,
) -> tuple[CollectionZone, ...]:
    restrictions = _restriction_layers(region.parent, selected)
    indices = (
        range(len(selected)) if limit is None
        else _retained_indices(restrictions, limit)
    )
    return tuple(
        CollectionZone(
            selected[index].zone_id,
            _feature(selected[index], grid.crs, restrictions[index]),
        )
        for index in indices
    )


def _retained_indices(restrictions: list[list[str]], limit: int) -> list[int]:
    """Keep the union of the top results for every supported exclusion set."""
    layer_ids = sorted({layer for layers in restrictions for layer in layers})
    overlaps = [set(layers) for layers in restrictions]
    keep: set[int] = set()
    for size in range(len(layer_ids) + 1):
        for excluded in combinations(layer_ids, size):
            eligible = (
                index for index, layers in enumerate(overlaps)
                if layers.isdisjoint(excluded)
            )
            keep.update(islice(eligible, limit))
    return sorted(keep)


def regional_collection(
    region: Path, grid: Grid, members: tuple[CollectionZone, ...],
    names: dict[str, str],
) -> Collection:
    if members:
        lon, lat = members[0].feature["properties"]["center"]
    else:
        west, south, east, north = grid.bbox
        lon, lat = _transformer(grid.crs, config.WGS84_CRS).transform(
            (west + east) / 2, (south + north) / 2,
        )
    return Collection(region.name, lon, lat, members, names=names)


def build_exposure(region: Path) -> Collection:
    grid = chunked_store.read_grid(region)
    zones = build_zones(region_pairs(region, grid))
    ranked = [identify_zone(zone, grid.crs) for zone in zones]
    ranked.sort(key=lambda zone: (-zone.zone.height_max, zone.zone_id))
    members = collection_members(
        region, grid, list(spaced_zones(ranked)), limit=EXPOSURE_ZONE_LIMIT,
    )
    return regional_collection(region, grid, members, exposure_names(region))
