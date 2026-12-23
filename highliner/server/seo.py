"""Crawler-facing sitemap generation and route-specific HTML metadata."""

from __future__ import annotations

import json
import re
import sqlite3
from html import escape
from pathlib import Path
from threading import Lock
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from fastapi import FastAPI

from highliner.core.collections import COLLECTIONS_DB
from highliner.core.localized_slugs import (
    LANGS,
    collection_path,
    country_id_from_slug,
    decode_segment,
    id_from_slug,
    load_slugs,
    map_path,
    region_table,
)
from highliner.server.repositories.collections import CollectionConnectionPool
from highliner.server.router.deps import build_region_index, countries_from_index

# For SEO: the one public origin used in crawler-visible URLs and metadata.
CANONICAL_ORIGIN = "https://highlinescout.com"
METHODOLOGY_PATHS = (
    "/en/how-it-works",
    "/ca/how-it-works",
    "/es/how-it-works",
)
SOCIAL_CARD = "https://highlinescout.com/social-card.png"
SOCIAL_CARD_ALT = "Highline Scout logo on a forest-green background"
HEAD_TAG_PATTERN = re.compile(
    r"<title\b[^>]*>.*?</title\s*>|<meta\b[^>]*>|<link\b[^>]*>|"
    r"<script\b[^>]*>.*?</script\s*>",
    flags=re.DOTALL | re.IGNORECASE,
)
_COUNTRY_RE = re.compile(r"^[a-z0-9_-]+$")
_JSON_LD = json.dumps({
    "@context": "https://schema.org",
    "@type": "WebApplication",
    "name": "HighlineScout",
    "url": CANONICAL_ORIGIN + "/",
    "applicationCategory": "TravelApplication",
    "publisher": {"@type": "Organization", "name": "HighlineScout"},
}, separators=(",", ":"))
_MAP_COPY = (
    "{name} highline scouting map | Highline Scout",
    "Explore potential highline scouting zones in {name} with Highline Scout.",
)
_COLLECTION_DESCRIPTIONS = {
    "ca": "{name}. Possibles zones de highline per explorar amb Highline Scout.",
    "es": "{name}. Posibles zonas de highline para explorar con Highline Scout.",
    "en": "{name}. Potential highline scouting zones to review with Highline Scout.",
}
_FALLBACK_COLLECTION_NAMES = {
    "exposure": {
        "ca": "Els spots més exposats de {region}",
        "es": "Los spots más expuestos de {region}",
        "en": "The most exposed spots in {region}",
    },
    "rivers": {
        "ca": "Spots prop de rius a {region}",
        "es": "Spots cerca de ríos en {region}",
        "en": "Spots near rivers in {region}",
    },
}


def format_place_id(value: str) -> str:
    parts = [part for part in re.split(r"[_-]+", value) if part]
    return " ".join(part[:1].upper() + part[1:] for part in parts) or value


def is_seo_tag(tag: str) -> bool:
    lower_tag = tag.lower()
    if lower_tag.startswith("<title"):
        return True
    if lower_tag.startswith("<meta"):
        return bool(re.search(
            r"\b(?:name|property)\s*=\s*['\"](?:description|keywords|robots|"
            r"twitter:|og:)", lower_tag))
    if lower_tag.startswith("<link"):
        return bool(re.search(r"\brel\s*=\s*['\"]canonical['\"]", lower_tag)
                    or (re.search(r"\brel\s*=\s*['\"]alternate['\"]", lower_tag)
                        and "hreflang=" in lower_tag))
    return bool(lower_tag.startswith("<script")
                and "application/ld+json" in lower_tag)


def remove_seo_tags(head_content: str) -> str:
    return HEAD_TAG_PATTERN.sub(
        lambda match: "" if is_seo_tag(match.group()) else match.group(),
        head_content,
    )


def inject_metadata(document: str, lang: str, metadata: str) -> str:
    document = re.sub(r"<html\b[^>]*>", f'<html lang="{escape(lang)}">',
                      document, count=1)
    return re.sub(
        r"(<head\b[^>]*>)(.*?)(</head>)",
        lambda match: (
            f"{match.group(1)}"
            f"{remove_seo_tags(match.group(2))}"
            f"{metadata}{match.group(3)}"
        ),
        document,
        count=1,
        flags=re.DOTALL | re.IGNORECASE,
    )


def _attr(value: str) -> str:
    return escape(value, quote=True)


def metadata_tags(
    title: str, description: str, canonical: str,
    alternates: dict[str, str] | None,
) -> str:
    tags = (
        f"<title>{escape(title)}</title>"
        f'<meta name="description" content="{_attr(description)}">'
        f'<link rel="canonical" href="{_attr(canonical)}">'
    )
    if alternates:
        tags += "".join(
            f'<link rel="alternate" hreflang="{_attr(lang)}" '
            f'href="{_attr(href)}">'
            for lang, href in alternates.items()
        )
    return tags + (
        f'<meta property="og:title" content="{_attr(title)}">'
        f'<meta property="og:description" content="{_attr(description)}">'
        f'<meta property="og:url" content="{_attr(canonical)}">'
        '<meta property="og:type" content="website">'
        f'<meta property="og:image" content="{SOCIAL_CARD}">'
        '<meta property="og:image:width" content="1200">'
        '<meta property="og:image:height" content="630">'
        f'<meta property="og:image:alt" content="{SOCIAL_CARD_ALT}">'
        '<meta name="twitter:card" content="summary_large_image">'
        f'<meta name="twitter:title" content="{_attr(title)}">'
        f'<meta name="twitter:description" content="{_attr(description)}">'
        f'<script type="application/ld+json">{_JSON_LD}</script>'
    )


def methodology_metadata(path: str) -> tuple[str, str]:
    lang, title, description = {
        "/en/how-it-works": (
            "en", "How it works | Highline Scout",
            "Find potential highline spots to scout with Highline Scout.",
        ),
        "/ca/how-it-works": (
            "ca", "Com funciona | Highline Scout",
            "Descobreix possibles spots de highline per explorar amb Highline Scout.",
        ),
        "/es/how-it-works": (
            "es", "Cómo funciona | Highline Scout",
            "Descubre posibles spots de highline para explorar con Highline Scout.",
        ),
    }[path]
    canonical = f"{CANONICAL_ORIGIN}{path}"
    alternates = {
        code: f"{CANONICAL_ORIGIN}/{code}/how-it-works" for code in LANGS
    }
    alternates["x-default"] = alternates["en"]
    return lang, metadata_tags(title, description, canonical, alternates)


def _absolute(path: str) -> str:
    return f"{CANONICAL_ORIGIN}{path}"


def _hreflang_links(paths: dict[str, str]) -> dict[str, str]:
    alternates = {lang: _absolute(paths[lang]) for lang in LANGS}
    alternates["x-default"] = alternates["en"]
    return alternates


def _self_alternates(path: str) -> dict[str, str]:
    # Unlocalized pages serve every UI language from one URL.
    url = _absolute(path)
    alternates = {lang: url for lang in LANGS}
    alternates["x-default"] = url
    return alternates


def _country_entries(data_dir: Path) -> list[Any]:
    return countries_from_index(build_region_index(data_dir))


def _snapshot_id(
    country_dir: Path, pool: CollectionConnectionPool,
) -> str | None:
    try:
        with pool.connect(country_dir / COLLECTIONS_DB) as db:
            if db is None:
                return None
            snapshot = db.execute("SELECT snapshot_id FROM snapshot").fetchone()
            return None if snapshot is None else str(snapshot[0])
    except sqlite3.Error:
        return None


def _collection_rows(
    country_dir: Path, pool: CollectionConnectionPool,
) -> list[sqlite3.Row]:
    try:
        with pool.connect(country_dir / COLLECTIONS_DB) as db:
            if db is None:
                return []
            snapshot = db.execute("SELECT snapshot_id FROM snapshot").fetchone()
            if snapshot is None:
                return []
            rows = db.execute(
                "SELECT kind, region, name, names FROM collection "
                "ORDER BY kind, region"
            ).fetchall()
            return list(rows)
    except sqlite3.Error:
        return []


def sitemap_cache_key(
    data_dir: Path, pool: CollectionConnectionPool,
    countries: list[Any] | None = None,
) -> tuple[tuple[str, str | None], ...]:
    entries = _country_entries(data_dir) if countries is None else countries
    return tuple(
        (entry.id, _snapshot_id(data_dir / entry.id, pool))
        for entry in entries
    )


def _url_xml(loc: str, alternates: dict[str, str] | None = None) -> str:
    links = ""
    if alternates:
        links = "".join(
            f'<xhtml:link rel="alternate" hreflang="{xml_escape(lang)}" '
            f'href="{xml_escape(href)}"/>'
            for lang, href in alternates.items()
        )
    return f"<url><loc>{xml_escape(loc)}</loc>{links}</url>"


def _methodology_sitemap_entries() -> list[str]:
    paths = {lang: f"/{lang}/how-it-works" for lang in LANGS}
    alternates = _hreflang_links(paths)
    return [
        _url_xml(_absolute(paths[lang]), alternates) for lang in LANGS
    ]


def _collection_sitemap_entries(country: str, rows: list[sqlite3.Row]) -> list[str]:
    entries: list[str] = []
    for row in rows:
        paths = {
            lang: collection_path(lang, country, row["kind"], row["region"])
            for lang in LANGS
        }
        alternates = _hreflang_links(paths)
        entries.extend(_url_xml(_absolute(paths[lang]), alternates) for lang in LANGS)
    return entries


def build_sitemap_xml(
    data_dir: Path, pool: CollectionConnectionPool,
    countries: list[Any] | None = None,
    snapshots: dict[str, str | None] | None = None,
) -> bytes:
    entries = [_url_xml(f"{CANONICAL_ORIGIN}/")]
    entries.extend(_methodology_sitemap_entries())
    for entry in _country_entries(data_dir) if countries is None else countries:
        map_url = map_path(entry.id)
        entries.append(_url_xml(_absolute(map_url), _self_alternates(map_url)))
        snapshot_id = (
            _snapshot_id(data_dir / entry.id, pool)
            if snapshots is None else snapshots.get(entry.id)
        )
        rows = (
            _collection_rows(data_dir / entry.id, pool)
            if snapshot_id is not None else []
        )
        entries.extend(_collection_sitemap_entries(entry.id, rows))
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml">'
        f"{''.join(entries)}</urlset>"
    )
    return xml.encode("utf-8")


def cached_sitemap_xml(app: FastAPI) -> bytes:
    data_dir: Path = app.state.data_dir
    pool: CollectionConnectionPool = app.state.collection_connections
    lock: Lock = app.state.sitemap_lock
    with lock:
        countries = _country_entries(data_dir)
        key = sitemap_cache_key(data_dir, pool, countries)
        cached = getattr(app.state, "sitemap_cache", None)
        if cached is not None and cached[0] == key:
            xml: bytes = cached[1]
            return xml
        xml = build_sitemap_xml(
            data_dir, pool, countries, dict(key),
        )
        app.state.sitemap_cache = (key, xml)
        return xml


def _parse_collection_path(path: str) -> dict[str, str] | None:
    segments = [decode_segment(part) for part in path.strip("/").split("/") if part]
    if len(segments) not in (6, 7) or segments[0] not in LANGS:
        return None
    lang = segments[0]
    routes = load_slugs()["routes"][lang]
    if segments[1] != routes[0] or segments[3] != routes[1]:
        return None
    slugs = load_slugs()
    country = country_id_from_slug(segments[2], lang)
    kind = id_from_slug(segments[4], lang, slugs["collection_slugs"])
    region = id_from_slug(segments[5], lang, region_table(country))
    parsed = {
        "lang": lang, "country": country, "kind": kind, "region": region,
    }
    if len(segments) == 7:
        parsed["item_id"] = segments[6]
    return parsed


def _parse_map_path(path: str) -> str | None:
    segments = [decode_segment(part) for part in path.strip("/").split("/") if part]
    if (len(segments) == 2 and segments[0] == "map"
            and _COUNTRY_RE.fullmatch(segments[1])):
        return country_id_from_slug(segments[1])
    return None


def _country_label(data_dir: Path, country: str) -> str:
    for entry in _country_entries(data_dir):
        if entry.id == country:
            return entry.display_name or format_place_id(country)
    return format_place_id(country)


def _names_from_row(row: sqlite3.Row) -> dict[str, str]:
    try:
        payload = json.loads(row["names"]) if row["names"] else {}
    except (TypeError, json.JSONDecodeError):
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    names = {
        lang: str(payload[lang])
        for lang in LANGS
        if isinstance(payload.get(lang), str) and payload[lang]
    }
    fallback = str(row["name"] or "")
    return {lang: names.get(lang) or fallback for lang in LANGS}


def _fallback_collection_name(kind: str, region: str, lang: str) -> str:
    templates = _FALLBACK_COLLECTION_NAMES.get(kind)
    region_label = format_place_id(region)
    if templates:
        return templates[lang].format(region=region_label)
    return f"{format_place_id(kind)} · {region_label}"


def _collection_label(
    data_dir: Path, pool: CollectionConnectionPool, parsed: dict[str, str],
) -> str:
    lang = parsed["lang"]
    rows = _collection_rows(data_dir / parsed["country"], pool)
    for row in rows:
        if row["kind"] == parsed["kind"] and row["region"] == parsed["region"]:
            label = _names_from_row(row).get(lang) or ""
            if label:
                return label
    return _fallback_collection_name(parsed["kind"], parsed["region"], lang)


def map_page_metadata(app: FastAPI, country: str) -> tuple[str, str]:
    name = _country_label(app.state.data_dir, country)
    title, description = (part.format(name=name) for part in _MAP_COPY)
    path = map_path(country)
    canonical = _absolute(path)
    return "en", metadata_tags(
        title, description, canonical, _self_alternates(path),
    )


def collection_page_metadata(app: FastAPI, parsed: dict[str, str]) -> tuple[str, str]:
    lang = parsed["lang"]
    name = _collection_label(
        app.state.data_dir, app.state.collection_connections, parsed,
    )
    title = f"{name} | Highline Scout"
    description = _COLLECTION_DESCRIPTIONS[lang].format(name=name)
    paths = {
        code: collection_path(
            code, parsed["country"], parsed["kind"], parsed["region"],
            parsed.get("item_id"),
        )
        for code in LANGS
    }
    canonical = _absolute(paths[lang])
    return lang, metadata_tags(
        title, description, canonical, _hreflang_links(paths),
    )


def route_metadata(app: FastAPI, path: str) -> tuple[str, str] | None:
    country = _parse_map_path(path)
    if country is not None:
        return map_page_metadata(app, country)
    parsed = _parse_collection_path(path)
    if parsed is None:
        return None
    return collection_page_metadata(app, parsed)


def render_public_html(
    index_html: Path, app: FastAPI, path: str, geoapify_key: str = "",
) -> str | None:
    metadata = route_metadata(app, path)
    if metadata is None:
        return None
    lang, tags = metadata
    document = inject_metadata(index_html.read_text(encoding="utf-8"), lang, tags)
    from highliner.server.seo_html import apply_route_body
    document = apply_route_body(document, app, path)
    if not geoapify_key:
        return document
    meta = (
        '<meta name="highliner-geoapify-key" '
        f'content="{escape(geoapify_key, quote=True)}">'
    )
    return document.replace("</head>", f"{meta}</head>", 1)


