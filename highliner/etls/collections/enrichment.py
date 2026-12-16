"""Resolve nearby place names and attributed photos for exposure collections."""

import logging
import re
import shutil
import sqlite3
import time
from collections.abc import Iterator
from pathlib import Path
from tempfile import NamedTemporaryFile

import requests

from highliner.core import config
from highliner.etls.services.commons_photos import USER_AGENT, find_photo
from highliner.etls.services.place_context import Gazetteer, Place

_LOG = logging.getLogger(__name__)
_MISS_TTL = 7 * 86400
SCHEMA = """
CREATE TABLE IF NOT EXISTS enrichment_import (
    filename TEXT PRIMARY KEY
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS zone_place (
    zone_id TEXT PRIMARY KEY, place_id INTEGER NOT NULL, name TEXT NOT NULL,
    feature_code TEXT NOT NULL, distance_m INTEGER NOT NULL,
    name_source TEXT NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS zone_place_location (
    zone_id TEXT PRIMARY KEY REFERENCES zone_place(zone_id) ON DELETE CASCADE,
    center_lon REAL NOT NULL, center_lat REAL NOT NULL,
    place_lon REAL NOT NULL, place_lat REAL NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS gazetteer_cache (
    id INTEGER PRIMARY KEY CHECK (id = 1), fingerprint TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS place_photo (
    place_id INTEGER PRIMARY KEY, checked_at INTEGER NOT NULL,
    image_url TEXT, image_source TEXT, image_creator TEXT,
    image_license TEXT, image_license_url TEXT
);
CREATE TABLE IF NOT EXISTS enriched_snapshot (
    snapshot_id TEXT PRIMARY KEY
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS collection_cover (
    kind TEXT NOT NULL, region TEXT NOT NULL, snapshot_id TEXT NOT NULL,
    image_url TEXT, image_source TEXT, image_creator TEXT,
    image_license TEXT, image_license_url TEXT,
    PRIMARY KEY (kind, region)
) WITHOUT ROWID;
CREATE VIEW IF NOT EXISTS zone_enrichment AS
SELECT z.zone_id, z.name, z.feature_code, z.distance_m, z.name_source,
       p.image_url, p.image_source, p.image_creator,
       p.image_license, p.image_license_url
FROM zone_place AS z LEFT JOIN place_photo AS p USING (place_id);
"""


def download_gazetteer(country: Path) -> Path:
    code_file = country / "country_code"
    code = code_file.read_text().strip().upper() if code_file.exists() else ""
    if not re.fullmatch(r"[A-Z]{2}", code):
        raise ValueError(f"{country} needs a country_code file or --gazetteer")
    legacy = config.CACHE_DIR / "ranking-geonames" / f"{code}.zip"
    if legacy.exists():
        return legacy
    destination = config.CACHE_DIR / "collections-geonames" / f"{code}.zip"
    if destination.exists():
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent) as temp, requests.get(
        f"https://download.geonames.org/export/dump/{code}.zip",
        headers={"User-Agent": USER_AGENT}, timeout=30, stream=True,
    ) as response:
        response.raise_for_status()
        shutil.copyfileobj(response.raw, temp)
        temp.flush()
        # Both files live on the same filesystem, so readers never see a partial ZIP.
        try:
            destination.hardlink_to(temp.name)
        except FileExistsError:
            pass
    return destination


def _zone_centers(
    db: sqlite3.Connection, kind: str,
) -> Iterator[tuple[str, float, float]]:
    rows = db.execute("""
        SELECT DISTINCT zone_id,
               json_extract(zone, '$.properties.center[0]'),
               json_extract(zone, '$.properties.center[1]')
        FROM collection_zone WHERE kind = ?
    """, (kind,))
    yield from rows


def _zone_place(
    db: sqlite3.Connection, gazetteer: Gazetteer, zone_id: str, lon: float, lat: float,
) -> Place:
    cached = db.execute("""
        SELECT place_id, name, place_lat, place_lon, feature_code
        FROM zone_place JOIN zone_place_location USING (zone_id)
        WHERE zone_id = ? AND center_lon = ? AND center_lat = ?
    """, (zone_id, lon, lat)).fetchone()
    if cached is not None:
        return Place(*cached)

    place, distance = gazetteer.match(lat, lon)
    db.execute("INSERT OR REPLACE INTO zone_place VALUES (?, ?, ?, ?, ?, ?)", (
        zone_id, place.id, place.name, place.code, distance,
        f"https://www.geonames.org/{place.id}/",
    ))
    db.execute("INSERT INTO zone_place_location VALUES (?, ?, ?, ?, ?)", (
        zone_id, lon, lat, place.longitude, place.latitude,
    ))
    return place


def _persist_names(
    db: sqlite3.Connection, gazetteer: Gazetteer, kind: str,
) -> dict[str, Place]:
    matches = {
        zone_id: _zone_place(db, gazetteer, zone_id, lon, lat)
        for zone_id, lon, lat in _zone_centers(db, kind)
    }
    db.executemany("INSERT OR IGNORE INTO active_zone VALUES (?)", (
        (zone_id,) for zone_id in matches
    ))
    return matches


def _cache_photo(
    db: sqlite3.Connection, session: requests.Session, place: Place,
) -> bool:
    current = db.execute(
        "SELECT image_url, checked_at FROM place_photo WHERE place_id = ?", (place.id,),
    ).fetchone()
    now = int(time.time())
    if current and (current[0] or current[1] > now - _MISS_TTL):
        return False
    photo = find_photo(session, place)
    values = (
        photo.image_url, photo.image_source, photo.image_creator,
        photo.image_license, photo.image_license_url,
    ) if photo else (None,) * 5
    db.execute("""
        INSERT INTO place_photo VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(place_id) DO UPDATE SET
            checked_at=excluded.checked_at, image_url=excluded.image_url,
            image_source=excluded.image_source,
            image_creator=excluded.image_creator,
            image_license=excluded.image_license,
            image_license_url=excluded.image_license_url
        WHERE place_photo.image_url IS NULL
    """, (place.id, now, *values))
    return True


def _enrich_photos(
    db: sqlite3.Connection, matches: dict[str, Place], kind: str, photo_limit: int,
) -> None:
    rows = db.execute(
        "SELECT zone_id FROM collection_zone WHERE kind = ? AND position <= ? "
        "ORDER BY position, region",
        (kind, photo_limit),
    )
    places = {matches[zone_id].id: matches[zone_id]
              for (zone_id,) in rows if zone_id in matches}
    with requests.Session() as session:
        session.headers["User-Agent"] = USER_AGENT
        failures = 0
        for place in places.values():
            try:
                if _cache_photo(db, session, place):
                    time.sleep(1)
                failures = 0
            except requests.RequestException as exc:
                failures += 1
                _LOG.warning("Photo lookup failed for GeoNames %s: %s", place.id, exc)
                response = exc.response
                throttled = response is not None and response.status_code == 429
                if failures >= 3 or throttled:
                    _LOG.warning("Stopping photo lookups for this run.")
                    break
                time.sleep(2)


def _write_covers(
    db: sqlite3.Connection, kind: str, photo_limit: int,
    eligible: dict[str, Place],
) -> None:
    photos = {
        row[0]: row[1:] for row in db.execute(
            "SELECT zone_id, image_url, image_source, image_creator, "
            "image_license, image_license_url FROM zone_enrichment "
            "WHERE image_url IS NOT NULL"
        )
    } if photo_limit else {}
    covers: dict[str, tuple[str | None, ...]] = {}
    for region, zone_id in db.execute(
        "SELECT region, zone_id FROM collection_zone WHERE kind = ? "
        "ORDER BY region, position", (kind,),
    ):
        if zone_id in photos and zone_id in eligible:
            covers.setdefault(region, photos[zone_id])

    snapshot_id, = db.execute("SELECT snapshot_id FROM snapshot").fetchone()
    regions = db.execute("SELECT region FROM collection WHERE kind = ?", (kind,))
    db.executemany("INSERT INTO collection_cover VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (
        (kind, region, snapshot_id, *covers.get(region, (None,) * 5))
        for (region,) in regions
    ))


def enrich_nearby(
    db: sqlite3.Connection, gazetteer: Gazetteer, kind: str, photo_limit: int,
) -> None:
    matches = _persist_names(db, gazetteer, kind)
    if kind == "rivers":
        gorge_zones = db.execute(
            "SELECT zone_id FROM zone_place "
            "WHERE feature_code IN ('CNYN', 'GRGE') AND distance_m <= 3000"
        )
        matches = {zone_id: matches[zone_id]
                   for zone_id, in gorge_zones if zone_id in matches}
    _enrich_photos(db, matches, kind, photo_limit)
    _write_covers(db, kind, photo_limit, matches)
