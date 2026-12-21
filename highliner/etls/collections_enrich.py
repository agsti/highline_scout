"""Enrich scouting-zone collections with nearby names and attributed images."""

import argparse
import logging
import sqlite3
from contextlib import closing
from hashlib import file_digest
from pathlib import Path

from highliner.core import config
from highliner.core.collections import COLLECTIONS_DB
from highliner.etls.collections.database import (
    import_legacy_enrichment,
    initialize_enrichment,
)
from highliner.etls.collections.enrichment import download_gazetteer
from highliner.etls.collections.registry import COLLECTION_KINDS
from highliner.etls.collections.river_covers import enrich_river_covers
from highliner.etls.services.place_context import Gazetteer


def _prepare_matches(db: sqlite3.Connection, gazetteer_path: Path) -> None:
    with gazetteer_path.open("rb") as dump:
        fingerprint = "match-v1:" + file_digest(dump, "sha256").hexdigest()
    cached = db.execute(
        "SELECT fingerprint FROM gazetteer_cache WHERE id = 1"
    ).fetchone()
    if cached != (fingerprint,):
        db.execute("DELETE FROM zone_place")
        db.execute(
            "INSERT OR REPLACE INTO gazetteer_cache VALUES (1, ?)", (fingerprint,),
        )
    db.execute("CREATE TEMP TABLE active_zone (zone_id TEXT PRIMARY KEY) WITHOUT ROWID")


def _refresh_enrichment(
    db: sqlite3.Connection, gazetteer: Gazetteer, photo_limit: int, country: str,
) -> None:
    db.execute("DELETE FROM collection_cover")
    for kind, definition in COLLECTION_KINDS.items():
        if definition.enrich is not None:
            definition.enrich(db, gazetteer, kind, photo_limit)
    if photo_limit:
        enrich_river_covers(db, photo_limit, country)
    db.execute(
        "DELETE FROM zone_place WHERE zone_id NOT IN (SELECT zone_id FROM active_zone)"
    )
    db.execute("DELETE FROM enriched_snapshot")
    db.execute("INSERT INTO enriched_snapshot SELECT snapshot_id FROM snapshot")


def enrich_collections(country: Path, gazetteer_path: Path, photo_limit: int) -> Path:
    output = country / COLLECTIONS_DB
    uri = output.resolve().as_uri() + "?mode=rw"
    gazetteer = Gazetteer(gazetteer_path)
    with closing(sqlite3.connect(uri, uri=True, timeout=60)) as db:
        initialize_enrichment(db)
        # Keep a reserved writer lock during lookups. Defer the exclusive lock
        # until commit so pagination can continue while HTTP requests run.
        db.execute("PRAGMA cache_spill = OFF")
        with db:
            db.execute("BEGIN IMMEDIATE")
            import_legacy_enrichment(db, country)
            _prepare_matches(db, gazetteer_path)
            _refresh_enrichment(db, gazetteer, photo_limit, country.name)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("country")
    parser.add_argument("--data-dir", type=Path, default=config.DATA_DIR)
    parser.add_argument("--gazetteer", type=Path, help="Local GeoNames ZIP or text")
    parser.add_argument("--photo-limit", type=int, default=20,
                        help="Photo lookups per collection, 0 for names only")
    args = parser.parse_args()
    if args.country in {"", ".", ".."} or Path(args.country).name != args.country:
        parser.error("Use a country directory name.")
    if args.photo_limit < 0:
        parser.error("Use a nonnegative photo limit.")
    logging.basicConfig(level=logging.INFO)
    country = args.data_dir / args.country
    if not (country / COLLECTIONS_DB).is_file():
        parser.error(f"Build the collections snapshot for {args.country} first.")
    print(enrich_collections(
        country, args.gazetteer or download_gazetteer(country), args.photo_limit,
    ))


if __name__ == "__main__":
    main()
