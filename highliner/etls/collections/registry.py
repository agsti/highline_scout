"""Register collection kinds and their builders and enrichers here."""

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from highliner.etls.collections.enrichment import enrich_exposure
from highliner.etls.collections.exposure import build_exposure
from highliner.etls.collections.models import Collection
from highliner.etls.services.place_context import Gazetteer

Enricher = Callable[[sqlite3.Connection, Gazetteer, str, int], None]


@dataclass(frozen=True)
class CollectionKind:
    build: Callable[[Path], Collection]
    enrich: Enricher | None = None


COLLECTION_KINDS = {"exposure": CollectionKind(build_exposure, enrich_exposure)}
