"""Publish an indexed collections snapshot for a country."""

import json
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from highliner.core.collections import COLLECTIONS_DB
from highliner.etls.collections.database import (
    import_legacy_enrichment,
    initialize_enrichment,
)
from highliner.etls.collections.models import Collection
from highliner.etls.collections.registry import COLLECTION_KINDS

_SCHEMA = """
CREATE TABLE snapshot (snapshot_id TEXT PRIMARY KEY) WITHOUT ROWID;
CREATE TABLE collection (
    kind TEXT NOT NULL, region TEXT NOT NULL, name TEXT NOT NULL,
    center_lon REAL NOT NULL, center_lat REAL NOT NULL, image_url TEXT,
    PRIMARY KEY (kind, region)
) WITHOUT ROWID;
CREATE TABLE collection_zone (
    kind TEXT NOT NULL, region TEXT NOT NULL, position INTEGER NOT NULL,
    zone_id TEXT NOT NULL, zone TEXT NOT NULL,
    PRIMARY KEY (kind, region, position),
    FOREIGN KEY (kind, region) REFERENCES collection (kind, region)
) WITHOUT ROWID;
"""


def _write_collection(
    db: sqlite3.Connection, kind: str, region: str, collection: Collection,
) -> None:
    db.execute("INSERT INTO collection VALUES (?, ?, ?, ?, ?, ?)", (
        kind, region, collection.name, collection.center_lon, collection.center_lat,
        collection.image_url,
    ))
    db.executemany("INSERT INTO collection_zone VALUES (?, ?, ?, ?, ?)", (
        (kind, region, position, zone.zone_id,
         json.dumps(zone.feature, separators=(",", ":")))
        for position, zone in enumerate(collection.zones, 1)
    ))


def _snapshot_id(db: sqlite3.Connection) -> str:
    digest = sha256(b"collections-v1")
    for query in (
        "SELECT * FROM collection ORDER BY kind, region",
        "SELECT * FROM collection_zone ORDER BY kind, region, position",
    ):
        for row in db.execute(query):
            digest.update(json.dumps(row, separators=(",", ":")).encode())
    return digest.hexdigest()


def _publish(pending: Path, snapshot: Path) -> None:
    if not snapshot.is_file():
        with closing(sqlite3.connect(pending)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            import_legacy_enrichment(db, snapshot.parent)
        # A concurrent build may have already initialized the shared database.
        try:
            snapshot.hardlink_to(pending)
        except FileExistsError:
            pass
        else:
            return

    uri = snapshot.resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, timeout=60)) as db:
        initialize_enrichment(db)
        staging_uri = pending.resolve().as_uri() + "?mode=ro"
        db.execute("ATTACH DATABASE ? AS pending", (staging_uri,))
        with db:
            db.execute("BEGIN IMMEDIATE")
            before = db.execute("SELECT snapshot_id FROM main.snapshot").fetchone()
            after = db.execute("SELECT snapshot_id FROM pending.snapshot").fetchone()
            if before != after:
                db.execute("DELETE FROM main.collection_zone")
                db.execute("DELETE FROM main.collection")
                db.execute("DELETE FROM main.snapshot")
                db.execute(
                    "INSERT INTO main.collection SELECT * FROM pending.collection"
                )
                db.execute(
                    "INSERT INTO main.collection_zone "
                    "SELECT * FROM pending.collection_zone"
                )
                db.execute("INSERT INTO main.snapshot SELECT * FROM pending.snapshot")
            import_legacy_enrichment(db, snapshot.parent)


def rebuild_collections(country_dir: Path) -> Path:
    regions = sorted(p.parent for p in country_dir.glob("*/grid.json"))
    if not regions:
        raise ValueError(f"No terrain regions found in {country_dir}")

    snapshot = country_dir / COLLECTIONS_DB
    with TemporaryDirectory(prefix=".collections-", dir=country_dir) as temporary:
        pending = Path(temporary) / COLLECTIONS_DB
        with closing(sqlite3.connect(pending)) as db, db:
            initialize_enrichment(db)
            db.executescript(_SCHEMA)
            for region in regions:
                for kind, definition in COLLECTION_KINDS.items():
                    _write_collection(db, kind, region.name, definition.build(region))
            db.execute("INSERT INTO snapshot VALUES (?)", (_snapshot_id(db),))
        _publish(pending, snapshot)
    return snapshot
