"""Publish an indexed collections snapshot for a country."""

import json
import logging
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from highliner.core.collection_map import collection_map
from highliner.core.collections import COLLECTIONS_DB
from highliner.etls.collections.database import (
    import_legacy_enrichment,
    initialize_enrichment,
)
from highliner.etls.collections.models import Collection
from highliner.etls.collections.registry import COLLECTION_KINDS
from highliner.etls.collections.terrain import RegionTerrain

_LOG = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE snapshot (snapshot_id TEXT PRIMARY KEY) WITHOUT ROWID;
CREATE TABLE collection (
    kind TEXT NOT NULL, region TEXT NOT NULL, name TEXT NOT NULL,
    center_lon REAL NOT NULL, center_lat REAL NOT NULL, image_url TEXT,
    names TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (kind, region)
) WITHOUT ROWID;
CREATE TABLE collection_zone (
    kind TEXT NOT NULL, region TEXT NOT NULL, position INTEGER NOT NULL,
    zone_id TEXT NOT NULL, zone TEXT NOT NULL,
    PRIMARY KEY (kind, region, position),
    FOREIGN KEY (kind, region) REFERENCES collection (kind, region)
) WITHOUT ROWID;
"""


_MAP_SCHEMA = """
CREATE TABLE IF NOT EXISTS collection_map (
    kind TEXT NOT NULL, region TEXT NOT NULL, points TEXT NOT NULL,
    PRIMARY KEY (kind, region),
    FOREIGN KEY (kind, region) REFERENCES collection (kind, region)
) WITHOUT ROWID
"""


def _write_collection(
    db: sqlite3.Connection, kind: str, region: str, collection: Collection,
) -> None:
    db.execute("INSERT INTO collection VALUES (?, ?, ?, ?, ?, ?, ?)", (
        kind, region, collection.name, collection.center_lon, collection.center_lat,
        collection.image_url,
        json.dumps(collection.names, ensure_ascii=False, sort_keys=True),
    ))
    points = collection_map(
        (position, zone.zone_id, zone.feature)
        for position, zone in enumerate(collection.zones, 1)
    )
    db.execute("INSERT INTO collection_map VALUES (?, ?, ?)", (
        kind, region, json.dumps(points, separators=(",", ":")),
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


def ensure_collection_names(db: sqlite3.Connection) -> None:
    if "names" not in {row[1] for row in db.execute("PRAGMA table_info(collection)")}:
        db.execute("ALTER TABLE collection ADD COLUMN names TEXT NOT NULL DEFAULT '{}'")


def _publish_kind(db: sqlite3.Connection, kind: str) -> None:
    before, = db.execute("SELECT snapshot_id FROM main.snapshot").fetchone()
    db.execute("DELETE FROM main.collection_map WHERE kind = ?", (kind,))
    db.execute("DELETE FROM main.collection_zone WHERE kind = ?", (kind,))
    db.execute("DELETE FROM main.collection WHERE kind = ?", (kind,))
    db.execute("INSERT INTO main.collection SELECT * FROM pending.collection")
    db.execute("INSERT INTO main.collection_zone SELECT * FROM pending.collection_zone")
    db.execute("INSERT INTO main.collection_map SELECT * FROM pending.collection_map")
    after = _snapshot_id(db)
    if before == after:
        return

    db.execute("UPDATE main.snapshot SET snapshot_id = ?", (after,))
    # Covers are specific to a collection's membership and order. Zone
    # enrichment remains reusable by stable zone ID across collection kinds.
    db.execute("DELETE FROM main.collection_cover WHERE kind = ?", (kind,))
    db.execute(
        "UPDATE main.collection_cover SET snapshot_id = ? WHERE snapshot_id = ?",
        (after, before),
    )
    db.execute(
        "UPDATE OR REPLACE main.enriched_snapshot SET snapshot_id = ? "
        "WHERE snapshot_id = ?",
        (after, before),
    )


def _publish(
    pending: Path, snapshot: Path, kind: str | None, *, in_place: bool,
) -> None:
    if not in_place and not snapshot.is_file():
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
            ensure_collection_names(db)
            db.execute(_MAP_SCHEMA)
            if kind is None:
                _publish_all(db)
            else:
                _publish_kind(db, kind)
            import_legacy_enrichment(db, snapshot.parent)


def _publish_all(db: sqlite3.Connection) -> None:
    before = db.execute("SELECT snapshot_id FROM main.snapshot").fetchone()
    after = db.execute("SELECT snapshot_id FROM pending.snapshot").fetchone()
    if before == after:
        db.execute(
            "INSERT OR IGNORE INTO main.collection_map "
            "SELECT * FROM pending.collection_map",
        )
        return
    db.execute("DELETE FROM main.collection_map")
    db.execute("DELETE FROM main.collection_zone")
    db.execute("DELETE FROM main.collection")
    db.execute("DELETE FROM main.snapshot")
    db.execute("INSERT INTO main.collection SELECT * FROM pending.collection")
    db.execute("INSERT INTO main.collection_zone SELECT * FROM pending.collection_zone")
    db.execute("INSERT INTO main.collection_map SELECT * FROM pending.collection_map")
    db.execute("INSERT INTO main.snapshot SELECT * FROM pending.snapshot")


def rebuild_collections(
    country_dir: Path, *, only: str | None = None, in_place: bool = False,
) -> Path:
    snapshot = country_dir / COLLECTIONS_DB
    if in_place and not snapshot.is_file():
        raise ValueError(f"No existing collections database at {snapshot}")
    if only is not None and only not in COLLECTION_KINDS:
        raise ValueError(f"Unknown collection kind: {only}")
    kinds = COLLECTION_KINDS if only is None else {only: COLLECTION_KINDS[only]}
    regions = sorted(p.parent for p in country_dir.glob("*/grid.json"))
    if not regions:
        raise ValueError(f"No terrain regions found in {country_dir}")

    with TemporaryDirectory(prefix=".collections-", dir=country_dir) as temporary:
        pending = Path(temporary) / COLLECTIONS_DB
        with closing(sqlite3.connect(pending)) as db, db:
            initialize_enrichment(db)
            db.executescript(_SCHEMA)
            db.execute(_MAP_SCHEMA)
            for region in regions:
                terrain = RegionTerrain(region)
                for name, definition in kinds.items():
                    _LOG.info("Building %s/%s/%s", country_dir.name, region.name, name)
                    collection = definition.build(terrain)
                    if collection is not None:
                        _write_collection(db, name, region.name, collection)
            if only is not None and not db.execute(
                "SELECT 1 FROM collection LIMIT 1"
            ).fetchone():
                raise ValueError(f"No {only} collections built for {country_dir}")
            db.execute("INSERT INTO snapshot VALUES (?)", (_snapshot_id(db),))
        _publish(pending, snapshot, only, in_place=in_place)
    return snapshot
