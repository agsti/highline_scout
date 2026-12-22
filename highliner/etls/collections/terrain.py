"""Read and group precomputed terrain spans once per collection build region."""

import math
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import pyarrow.parquet as pq

from highliner.models.anchor import Anchor
from highliner.models.candidate import Candidate, PairFilter
from highliner.models.zone import Zone
from highliner.server.repositories import chunked_store, partition_cache
from highliner.server.repositories.chunked_store import Grid
from highliner.server.services.zones import group_zone_pairs, unique_candidates

PAIR_FILTER = PairFilter(math.nextafter(70, math.inf), 300, 0, math.inf)


def _iter_region_pairs(region: Path, grid: Grid) -> Iterator[Candidate]:
    for partition in sorted((region / "pairs").glob("q_*.parquet")):
        if not pq.read_metadata(partition).num_rows:  # type: ignore[no-untyped-call]
            continue
        columns = partition_cache.read_pair_columns(partition)
        yield from columns.select(grid.bbox, PAIR_FILTER)


def _share_anchors(candidates: Iterator[Candidate]) -> Iterator[Candidate]:
    anchors: dict[Anchor, Anchor] = {}
    for pair in candidates:
        yield Candidate(
            anchors.setdefault(pair.a, pair.a), anchors.setdefault(pair.b, pair.b),
            pair.length, pair.exposure, pair.height_diff,
        )


@dataclass(frozen=True)
class RegionTerrain:
    path: Path

    @cached_property
    def grid(self) -> Grid:
        return chunked_store.read_grid(self.path)

    @cached_property
    def groups(self) -> list[tuple[Zone, list[Candidate]]]:
        unique = unique_candidates(_iter_region_pairs(self.path, self.grid))
        return group_zone_pairs(list(_share_anchors(unique)))
