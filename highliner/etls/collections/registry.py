"""Register collection kinds and their builders and enrichers here."""

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

from highliner.etls.collections.enrichment import enrich_nearby
from highliner.etls.collections.exposure import build_exposure
from highliner.etls.collections.models import Collection
from highliner.etls.collections.rivers import build_rivers
from highliner.etls.collections.terrain import RegionTerrain
from highliner.etls.services.place_context import Gazetteer

Enricher = Callable[[sqlite3.Connection, Gazetteer, str, int], None]


@dataclass(frozen=True)
class CollectionKind:
    build: Callable[[RegionTerrain], Collection | None]
    enrich: Enricher | None = None


COLLECTION_KINDS = {
    "exposure": CollectionKind(build_exposure, enrich_nearby),
    "rivers": CollectionKind(build_rivers, enrich_nearby),
}
