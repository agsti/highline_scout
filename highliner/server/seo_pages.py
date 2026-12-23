"""Localized titles, descriptions, and 404 HTML for public pages."""

from __future__ import annotations

import json
import sqlite3
from html import escape
from pathlib import Path
from typing import Any

from fastapi.responses import HTMLResponse

from highliner.core.collections import COLLECTIONS_DB
from highliner.server.repositories.collections import CollectionConnectionPool
from highliner.server.router.deps import (
    build_region_index,
    countries_from_index,
    regions_in_country,
)

HTML_CACHE_HEADERS = {"Cache-Control": "no-cache"}
HOME_COPY = {
    "title": "HighlineScout | The smarter way to scout your next line",
    "description": (
        "Scout potential highline zones from lidar terrain, filter lines by "
        "length and exposure, and review ranked spots before visiting."
    ),
}
METHODOLOGY_COPY = {
    "/en/how-it-works": (
        "en", "How it works | Highline Scout",
        "Learn how Highline Scout finds cliff anchors, pairs them across "
        "deep gaps, and ranks potential highline zones to scout.",
    ),
    "/ca/how-it-works": (
        "ca", "Com funciona | Highline Scout",
        "Descobreix com Highline Scout troba ancoratges al cingle, els "
        "emparella sobre el buit i ordena possibles zones per explorar.",
    ),
    "/es/how-it-works": (
        "es", "Cómo funciona | Highline Scout",
        "Descubre cómo Highline Scout encuentra anclajes en el acantilado, "
        "los empareja sobre el vacío y ordena posibles zonas para explorar.",
    ),
}
_MAP_TITLES = {
    "en": "{name} highline map · {regions} | Highline Scout",
}
_MAP_DESCRIPTIONS = {
    "with_zones": (
        "Explore {regions} in {name}, with {count} ranked scouting zones "
        "and peak modeled exposure of {exposure} m."
    ),
    "regions_only": (
        "Explore {regions} of potential highline scouting zones in {name} "
        "with Highline Scout."
    ),
}
_COLLECTION_TITLES = "{name} · {zones} | Highline Scout"
_COLLECTION_DESCRIPTIONS = {
    "ca": {
        "full": (
            "{count} zones de highline ordenades a {region}, amb una "
            "exposició modelada màxima de {exposure} m i llargs de fins a {length} m."
        ),
        "count": (
            "{count} zones de highline ordenades a {region} per revisar "
            "amb Highline Scout."
        ),
        "plain": (
            "Revisa possibles zones de highline a {region} amb Highline Scout."
        ),
    },
    "es": {
        "full": (
            "{count} zonas de highline ordenadas en {region}, con una "
            "exposición modelada máxima de {exposure} m y vanos de hasta {length} m."
        ),
        "count": (
            "{count} zonas de highline ordenadas en {region} para revisar "
            "con Highline Scout."
        ),
        "plain": (
            "Revisa posibles zonas de highline en {region} con Highline Scout."
        ),
    },
    "en": {
        "full": (
            "{count} ranked highline scouting zones in {region}, with peak "
            "modeled exposure of {exposure} m and spans up to {length} m."
        ),
        "count": (
            "{count} ranked highline scouting zones in {region} to review "
            "with Highline Scout."
        ),
        "plain": (
            "Review potential highline scouting zones in {region} with "
            "Highline Scout."
        ),
    },
}
_ZONE_LABELS = {
    "ca": ("1 zona", "{n} zones"),
    "es": ("1 zona", "{n} zonas"),
    "en": ("1 zone", "{n} zones"),
}
_REGION_LABELS = {
    "en": ("1 mapped region", "{n} mapped regions"),
}
_NOT_FOUND_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>Page not found | Highline Scout</title>
    <meta name="robots" content="noindex">
    <meta name="description" content="This Highline Scout page does not exist.">
  </head>
  <body>
    <h1>Page not found</h1>
    <p>The page you requested is not available.</p>
    <p><a href="/">Back to Highline Scout</a></p>
  </body>
</html>
"""


def not_found_response() -> HTMLResponse:
    return HTMLResponse(
        _NOT_FOUND_HTML, status_code=404, headers=HTML_CACHE_HEADERS,
    )


def methodology_copy(path: str) -> tuple[str, str, str]:
    return METHODOLOGY_COPY[path]


def map_copy(
    app_data: Path, pool: CollectionConnectionPool, country: str,
) -> tuple[str, str, dict[str, Any]]:
    stats = map_stats(app_data, pool, country)
    name = str(stats["name"])
    regions = _region_label(int(stats["region_count"]))
    title = _MAP_TITLES["en"].format(name=name, regions=regions)
    if stats["zone_count"] and stats["max_exposure_m"] is not None:
        description = _MAP_DESCRIPTIONS["with_zones"].format(
            regions=regions, name=name,
            count=str(int(stats["zone_count"])),
            exposure=_meters(stats["max_exposure_m"]),
        )
    else:
        description = _MAP_DESCRIPTIONS["regions_only"].format(
            regions=regions, name=name,
        )
    return title, description, stats


def collection_copy(
    data_dir: Path, pool: CollectionConnectionPool, parsed: dict[str, str],
    label: str,
) -> tuple[str, str, dict[str, Any]]:
    lang = parsed["lang"]
    stats = collection_stats(
        data_dir / parsed["country"], pool, parsed["kind"], parsed["region"],
    )
    region = format_place_id(parsed["region"])
    zones = _zone_label(int(stats["zone_count"]), lang)
    title = (
        _COLLECTION_TITLES.format(name=label, zones=zones)
        if stats["zone_count"] else f"{label} | Highline Scout"
    )
    description = _collection_description(lang, region, stats)
    stats = {**stats, "name": label, "region_label": region, "lang": lang}
    return title, description, stats


def map_stats(
    data_dir: Path, pool: CollectionConnectionPool, country: str,
) -> dict[str, Any]:
    index = build_region_index(data_dir)
    regions = regions_in_country(index, country)
    name = format_place_id(country)
    for entry in countries_from_index(index):
        if entry.id == country:
            name = entry.display_name or name
            break
    totals = _country_zone_totals(data_dir / country, pool)
    return {
        "kind": "map",
        "country": country,
        "name": name,
        "region_count": len(regions),
        **totals,
    }


def collection_stats(
    country_dir: Path, pool: CollectionConnectionPool, kind: str, region: str,
) -> dict[str, Any]:
    empty = {"zone_count": 0, "max_exposure_m": None, "max_length_m": None}
    try:
        with pool.connect(country_dir / COLLECTIONS_DB) as db:
            if db is None:
                return empty
            row = db.execute("""
                SELECT COUNT(*) AS zone_count,
                       MAX(json_extract(zone, '$.properties.height_max'))
                           AS max_exposure_m,
                       MAX(json_extract(zone, '$.properties.length_max'))
                           AS max_length_m
                FROM collection_zone
                WHERE kind = ? AND region = ?
            """, (kind, region)).fetchone()
    except sqlite3.Error:
        return empty
    if row is None:
        return empty
    return {
        "zone_count": int(row["zone_count"] or 0),
        "max_exposure_m": _optional_float(row["max_exposure_m"]),
        "max_length_m": _optional_float(row["max_length_m"]),
    }


def country_exists(data_dir: Path, country: str) -> bool:
    return any(
        entry.id == country
        for entry in countries_from_index(build_region_index(data_dir))
    )


def collection_exists(
    data_dir: Path, pool: CollectionConnectionPool, country: str,
    kind: str, region: str,
) -> bool:
    if not country_exists(data_dir, country):
        return False
    try:
        with pool.connect(data_dir / country / COLLECTIONS_DB) as db:
            if db is None:
                return False
            row = db.execute(
                "SELECT 1 FROM collection WHERE kind = ? AND region = ?",
                (kind, region),
            ).fetchone()
            return row is not None
    except sqlite3.Error:
        return False


def stats_meta_tag(stats: dict[str, Any]) -> str:
    payload = json.dumps(stats, separators=(",", ":"), ensure_ascii=False)
    return (
        '<meta name="highliner-seo-stats" content="'
        f'{escape(payload, quote=True)}">'
    )


def format_place_id(value: str) -> str:
    parts = [part for part in value.replace("-", "_").split("_") if part]
    return " ".join(part[:1].upper() + part[1:] for part in parts) or value


def _country_zone_totals(
    country_dir: Path, pool: CollectionConnectionPool,
) -> dict[str, Any]:
    empty = {
        "collection_count": 0, "zone_count": 0,
        "max_exposure_m": None, "max_length_m": None,
    }
    try:
        with pool.connect(country_dir / COLLECTIONS_DB) as db:
            if db is None:
                return empty
            collections = db.execute("SELECT COUNT(*) FROM collection").fetchone()
            zones = db.execute("""
                SELECT COUNT(*) AS zone_count,
                       MAX(json_extract(zone, '$.properties.height_max'))
                           AS max_exposure_m,
                       MAX(json_extract(zone, '$.properties.length_max'))
                           AS max_length_m
                FROM collection_zone
            """).fetchone()
    except sqlite3.Error:
        return empty
    return {
        "collection_count": int(collections[0] if collections else 0),
        "zone_count": int(zones["zone_count"] or 0) if zones else 0,
        "max_exposure_m": _optional_float(
            None if zones is None else zones["max_exposure_m"],
        ),
        "max_length_m": _optional_float(
            None if zones is None else zones["max_length_m"],
        ),
    }


def _collection_description(
    lang: str, region: str, stats: dict[str, Any],
) -> str:
    templates = _COLLECTION_DESCRIPTIONS[lang]
    count = int(stats["zone_count"])
    has_peaks = (
        stats["max_exposure_m"] is not None and stats["max_length_m"] is not None
    )
    if count and has_peaks:
        return templates["full"].format(
            count=count, region=region,
            exposure=_meters(stats["max_exposure_m"]),
            length=_meters(stats["max_length_m"]),
        )
    if count:
        return templates["count"].format(count=count, region=region)
    return templates["plain"].format(region=region)


def _region_label(count: int) -> str:
    singular, plural = _REGION_LABELS["en"]
    if count == 1:
        return singular
    return plural.format(n=count)


def _zone_label(count: int, lang: str) -> str:
    singular, plural = _ZONE_LABELS[lang]
    if count == 1:
        return singular
    return plural.format(n=count)


def _meters(value: Any) -> str:
    return str(int(round(float(value))))


def _optional_float(value: Any) -> float | None:
    return None if value is None else float(value)
