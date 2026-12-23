"""Shared localized URL slugs for public map and collection routes."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

LANGS = ("ca", "es", "en")
LANG_INDEX = {"ca": 0, "es": 1, "en": 2}
SLUGS_PATH = Path(__file__).with_name("localized_slugs.json")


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


def map_path(country: str) -> str:
    return f"/map/{encode_segment(country)}"


def collection_path(
    lang: str, country: str, kind: str, region: str, item_id: str | None = None,
) -> str:
    data = load_slugs()
    map_segment, collection_segment = data["routes"][lang]
    parts = [
        lang,
        map_segment,
        localized_slug(country, lang, data["country_slugs"]),
        collection_segment,
        localized_slug(kind, lang, data["collection_slugs"]),
        localized_slug(region, lang, region_table(country)),
    ]
    if item_id:
        parts.append(item_id)
    return "/" + "/".join(encode_segment(part) for part in parts)
