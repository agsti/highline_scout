"""Shared database setup and one-time imports of the old enrichment caches."""

import sqlite3
from contextlib import closing
from pathlib import Path

from highliner.etls.collections.enrichment import SCHEMA

_LEGACY_TABLES = {
    "collections-enrichment.sqlite3": (
        "place_photo", "zone_place", "zone_place_location", "gazetteer_cache",
        "collection_cover", "enriched_snapshot",
    ),
    "ranking-enrichment.sqlite3": ("place_photo",),
}


def initialize_enrichment(db: sqlite3.Connection) -> None:
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)


def import_legacy_enrichment(db: sqlite3.Connection, country: Path) -> None:
    for name, tables in _LEGACY_TABLES.items():
        legacy = country / name
        if not legacy.is_file() or db.execute(
            "SELECT 1 FROM enrichment_import WHERE filename = ?", (name,),
        ).fetchone():
            continue
        uri = legacy.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as old:
            old.execute("BEGIN")
            existing = {
                row[0] for row in old.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            has_enrichment = db.execute(
                "SELECT 1 FROM enriched_snapshot LIMIT 1"
            ).fetchone() is not None
            for table in ("place_photo",) if has_enrichment else tables:
                if table in existing:
                    rows = old.execute(f"SELECT * FROM {table}")
                    values = ", ".join("?" for _ in rows.description)
                    db.executemany(
                        f"INSERT OR IGNORE INTO {table} VALUES ({values})", rows,
                    )
        db.execute("INSERT INTO enrichment_import VALUES (?)", (name,))
