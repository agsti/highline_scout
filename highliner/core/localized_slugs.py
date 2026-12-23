"""Shared localized URL slugs for public map and collection routes."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

LANGS = ("ca", "es", "en")
LANG_INDEX = {"ca": 0, "es": 1, "en": 2}
SLUGS_PATH = Path(__file__).with_name("localized_slugs.json")
_COUNTRY_SLUG_RE = re.compile(r"^[a-z0-9_-]+$")


@lru_cache(maxsize=1)
def load_slugs() -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(SLUGS_PATH.read_text(encoding="utf-8"))
    return payload


def encode_segment(value: str) -> str:
    """Encode one path segment the same way as JavaScript encodeURIComponent."""
    return quote(value, safe="-_.!~*'()")


def decode_segment(value: str) -> str:
    return unquote(value)


def localized_slug(
    item_id: str, lang: str, table: dict[str, list[str]] | None,
) -> str:
    if table and item_id in table:
        return str(table[item_id][LANG_INDEX[lang]])
    return item_id


def id_from_slug(
    slug: str, lang: str, table: dict[str, list[str]] | None,
) -> str:
    if not table or slug in table:
        return slug
    index = LANG_INDEX[lang]
    for item_id, values in table.items():
        if values[index] == slug:
            return item_id
    return slug


def region_table(country: str) -> dict[str, list[str]] | None:
    regions = load_slugs()["region_slugs"]
    table = regions.get(country)
    return table if isinstance(table, dict) else None


def _hyphenate_id(item_id: str) -> str:
    return item_id.replace("_", "-")


def _id_from_hyphenated(slug: str) -> str:
    if "_" in slug:
        return slug
    return slug.replace("-", "_")


def public_country_slug(country_id: str, lang: str | None = None) -> str:
    """Return the public URL slug for an internal country ID."""
    table = load_slugs()["country_slugs"]
    lookup_lang = "en" if lang is None else lang
    if country_id in table:
        return str(table[country_id][LANG_INDEX[lookup_lang]])
    return _hyphenate_id(country_id)


def country_id_from_slug(slug: str, lang: str | None = None) -> str:
    """Resolve a public country slug or legacy ID back to the internal ID."""
    table = load_slugs()["country_slugs"]
    if slug in table:
        return slug
    lookup_lang = "en" if lang is None else lang
    resolved = id_from_slug(slug, lookup_lang, table)
    if resolved != slug:
        return resolved
    return _id_from_hyphenated(slug)


def public_region_slug(
    region_id: str, country: str, lang: str | None = None,
) -> str:
    """Return the public URL slug for an internal region ID."""
    table = region_table(country)
    lookup_lang = "en" if lang is None else lang
    if table and region_id in table:
        return str(table[region_id][LANG_INDEX[lookup_lang]])
    return _hyphenate_id(region_id)


def region_id_from_slug(
    slug: str, country: str, lang: str | None = None,
) -> str:
    """Resolve a public region slug or legacy ID back to the internal ID."""
    table = region_table(country)
    if table and slug in table:
        return slug
    lookup_lang = "en" if lang is None else lang
    resolved = id_from_slug(slug, lookup_lang, table)
    if resolved != slug:
        return resolved
    return _id_from_hyphenated(slug)


def map_path(country: str) -> str:
    return f"/map/{encode_segment(public_country_slug(country))}"


def collection_path(
    lang: str, country: str, kind: str, region: str, item_id: str | None = None,
) -> str:
    data = load_slugs()
    map_segment, collection_segment = data["routes"][lang]
    parts = [
        lang,
        map_segment,
        public_country_slug(country, lang),
        collection_segment,
        localized_slug(kind, lang, data["collection_slugs"]),
        public_region_slug(region, country, lang),
    ]
    if item_id:
        parts.append(item_id)
    return "/" + "/".join(encode_segment(part) for part in parts)


def canonical_country_path(path: str) -> str:
    """Rewrite a public map path so its country segment uses the canonical slug."""
    segments = path.split("/")
    if len(segments) >= 3 and segments[1] == "map":
        return _rewrite_country_segment(segments, 2, None)
    if len(segments) >= 4 and segments[1] in LANGS:
        lang = segments[1]
        map_segment = load_slugs()["routes"][lang][0]
        if segments[2] == map_segment:
            return _rewrite_country_segment(segments, 3, lang)
    return path


def canonical_public_path(path: str) -> str:
    """Canonicalize trailing slashes plus country and region URL slugs."""
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/") or "/"
    path = canonical_country_path(path)
    return _canonical_region_path(path)


def _rewrite_country_segment(
    segments: list[str], index: int, lang: str | None,
) -> str:
    slug = decode_segment(segments[index])
    if not _COUNTRY_SLUG_RE.fullmatch(slug):
        return "/".join(segments)
    country_id = country_id_from_slug(slug, lang)
    segments[index] = encode_segment(public_country_slug(country_id, lang))
    return "/".join(segments)


def _canonical_region_path(path: str) -> str:
    segments = path.split("/")
    if len(segments) >= 6 and segments[1] == "map" and segments[3] == "collections":
        return _rewrite_region_segment(segments, 2, 5, None)
    if len(segments) >= 7 and segments[1] in LANGS:
        lang = segments[1]
        map_segment, collection_segment = load_slugs()["routes"][lang]
        if segments[2] == map_segment and segments[4] == collection_segment:
            return _rewrite_region_segment(segments, 3, 6, lang)
    return path


def _rewrite_region_segment(
    segments: list[str], country_index: int, region_index: int, lang: str | None,
) -> str:
    country_slug = decode_segment(segments[country_index])
    region_slug = decode_segment(segments[region_index])
    if not (
        _COUNTRY_SLUG_RE.fullmatch(country_slug)
        and _COUNTRY_SLUG_RE.fullmatch(region_slug)
    ):
        return "/".join(segments)
    country_id = country_id_from_slug(country_slug, lang)
    region_id = region_id_from_slug(region_slug, country_id, lang)
    segments[region_index] = encode_segment(
        public_region_slug(region_id, country_id, lang),
    )
    return "/".join(segments)
