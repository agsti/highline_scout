"""Choose credited covers from waterways listed in each Rivers collection."""

import json
import logging
import re
import sqlite3
import time
from dataclasses import astuple

import requests

from highliner.etls.services.commons_photos import USER_AGENT, find_river_photo

_LOG = logging.getLogger(__name__)
_MISS_TTL = 7 * 86400
_PREFIX = re.compile(r"^(?:r[ií]o|riu|river)\s+(?:(?:de|del)\s+)?", re.IGNORECASE)


def _cached_photo(
    db: sqlite3.Connection, session: requests.Session, name: str,
    center: tuple[float, float],
) -> tuple[str | None, ...]:
    lon, lat = center
    key = (name.casefold(), round(lon, 2), round(lat, 2))
    row = db.execute(
        "SELECT checked_at, photo FROM river_cover_photo "
        "WHERE name = ? AND lon = ? AND lat = ?", key,
    ).fetchone()
    now = int(time.time())
    if row and (row[1] or row[0] > now - _MISS_TTL):
        return tuple(json.loads(row[1])) if row[1] else ()
    photo = find_river_photo(session, name, lat, lon)
    values = astuple(photo) if photo else ()
    db.execute(
        "INSERT OR REPLACE INTO river_cover_photo VALUES (?, ?, ?, ?, ?)",
        (*key, now, json.dumps(values) if values else None),
    )
    time.sleep(1)
    return values


def _regional_photo(
    db: sqlite3.Connection, session: requests.Session, region: str,
    photo_limit: int, used_sources: set[str],
) -> tuple[str | None, ...]:
    seen: set[str] = set()
    rows = db.execute(
        "SELECT json_extract(zone, '$.properties.river_name'), "
        "json_extract(zone, '$.properties.center') FROM collection_zone "
        "WHERE kind = 'rivers' AND region = ? ORDER BY position", (region,),
    )
    for raw_name, center in rows:
        if not raw_name or not center:
            continue
        name = _PREFIX.sub("", raw_name.strip())
        if len(name) < 3 or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        try:
            photo = _cached_photo(db, session, name, tuple(json.loads(center)))
        except requests.RequestException as exc:
            _LOG.warning("River cover lookup failed for %s (%s): %s", region, name, exc)
            break
        if photo and photo[1] not in used_sources:
            return photo
        if len(seen) >= photo_limit:
            break
    return ()


def enrich_river_covers(
    db: sqlite3.Connection, photo_limit: int, country: str,
) -> None:
    db.execute("""
        CREATE TABLE IF NOT EXISTS river_cover_photo (
            name TEXT NOT NULL, lon REAL NOT NULL, lat REAL NOT NULL,
            checked_at INTEGER NOT NULL, photo TEXT,
            PRIMARY KEY (name, lon, lat)
        ) WITHOUT ROWID
    """)
    used_sources: set[str] = set()
    with requests.Session() as session:
        session.headers["User-Agent"] = USER_AGENT
        for region, *gorge in db.execute(
            "SELECT region, image_url, image_source, image_creator, "
            "image_license, image_license_url FROM collection_cover "
            "WHERE kind = 'rivers' ORDER BY region",
        ).fetchall():
            photo = _regional_photo(db, session, region, photo_limit, used_sources)
            if not photo and gorge[1] and gorge[1] not in used_sources:
                photo = tuple(gorge)
            if not photo and country == "spain" and region == "catalonia":
                photo = (
                    "/mont-rebei.jpg",
                    "https://commons.wikimedia.org/wiki/File:Congost_de_Mont-Rebei.jpg",
                    "Dandradem1977",
                    "CC BY-SA 4.0",
                    "https://creativecommons.org/licenses/by-sa/4.0/",
                )
            if photo and photo[1]:
                used_sources.add(photo[1])
            db.execute(
                "UPDATE collection_cover SET image_url = ?, image_source = ?, "
                "image_creator = ?, image_license = ?, image_license_url = ? "
                "WHERE kind = 'rivers' AND region = ?",
                (*(photo or (None,) * 5), region),
            )
