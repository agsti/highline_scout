"""Locate reusable Wikimedia Commons photographs of a named feature."""

import re
import unicodedata
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlsplit

import requests

from highliner.etls.services.place_context import Place

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "HighlineScout-Ranking/1.0 (https://highlinescout.com)"
_LICENSES = {
    "CC0", "CC BY 2.0", "CC BY 2.5", "CC BY 3.0", "CC BY 4.0",
    "CC BY-SA 2.0", "CC BY-SA 2.5", "CC BY-SA 3.0", "CC BY-SA 4.0",
}


@dataclass(frozen=True)
class Photo:
    image_url: str
    image_source: str
    image_creator: str
    image_license: str
    image_license_url: str


class _PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _plain(value: str) -> str:
    parser = _PlainText()
    parser.feed(value)
    return " ".join(" ".join(parser.parts).split())


def _words(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    plain = "".join(c for c in normalized if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", plain))


def _photo(page: dict[str, Any], name: str) -> Photo | None:
    info: dict[str, Any] = next(iter(page.get("imageinfo", [])), {})
    if info.get("mime") not in {"image/jpeg", "image/png", "image/webp"}:
        return None
    metadata = {k: v["value"] for k, v in info.get("extmetadata", {}).items()}
    license_name = metadata.get("LicenseShortName", "")
    description = _plain(metadata.get("ImageDescription", ""))
    title = page.get("title", "")
    searchable = f" {_words(title + ' ' + description)} "
    if license_name not in _LICENSES or f" {_words(name)} " not in searchable:
        return None
    url = info.get("thumburl", "")
    source = info.get("descriptionurl", "")
    license_url = metadata.get("LicenseUrl", "")
    creator = _plain(metadata.get("Artist", ""))
    thumbnail = urlsplit(url)
    if thumbnail.scheme != "https" or thumbnail.hostname not in {
        "thumb.wikimedia.org", "upload.wikimedia.org",
    }:
        return None
    urls = ((source, "commons.wikimedia.org"), (license_url, "creativecommons.org"))
    if not creator or any(urlsplit(u).scheme != "https" or urlsplit(u).hostname != h
                          for u, h in urls):
        return None
    url = thumbnail._replace(query="", fragment="").geturl()
    return Photo(url, source, creator, license_name, license_url)


def _query(session: requests.Session, params: dict[str, str]) -> dict[str, Any]:
    response = session.get(COMMONS_API, params={
        "action": "query", "format": "json", "formatversion": "2",
        "maxlag": "5", **params,
    }, timeout=15)
    response.raise_for_status()
    payload = response.json()
    if "error" in payload:
        code = payload["error"].get("code")
        raise requests.RequestException(f"Commons error: {code}")
    result: dict[str, Any] = payload.get("query", {})
    return result


def find_photo(session: requests.Session, place: Place) -> Photo | None:
    return _nearby_photo(
        session, place.name, f"{place.latitude}|{place.longitude}", "1500", "40",
    )


def _nearby_photo(
    session: requests.Session, name: str, coordinates: str, radius: str, limit: str,
) -> Photo | None:
    nearby = _query(session, {
        "list": "geosearch", "gsnamespace": "6", "gsprimary": "all",
        "gscoord": coordinates, "gsradius": radius, "gslimit": limit,
    })
    phrase = f" {_words(name)} "
    ids = [
        str(page["pageid"]) for page in nearby.get("geosearch", [])
        if phrase in f" {_words(page['title'])} "
    ][:5]
    if not ids:
        return None
    data = _query(session, {
        "pageids": "|".join(ids), "prop": "imageinfo", "iiurlwidth": "640",
        "iiprop": "url|mime|extmetadata",
        "iiextmetadatafilter": "Artist|LicenseShortName|LicenseUrl|ImageDescription",
    })
    pages = {str(page["pageid"]): page for page in data.get("pages", [])}
    for page_id in ids:
        photo = _photo(pages.get(page_id, {}), name)
        if photo:
            return photo
    return None


def find_river_photo(
    session: requests.Session, name: str, latitude: float, longitude: float,
) -> Photo | None:
    phrase = _words(name)
    if not phrase:
        return None
    try:
        data = _query(session, {
            "generator": "search", "gsrnamespace": "6", "gsrlimit": "10",
            "gsrsearch": f'"{phrase}" nearcoord:30km,{latitude},{longitude}',
            "prop": "imageinfo", "iiurlwidth": "640", "iiprop": "url|mime|extmetadata",
            "iiextmetadatafilter": (
                "Artist|LicenseShortName|LicenseUrl|ImageDescription"
            ),
        })
    except requests.RequestException as exc:
        if str(exc) != "Commons error: cirrussearch-too-busy-error":
            raise
        data = {}
    for page in sorted(data.get("pages", []), key=lambda page: page.get("index", 0)):
        if photo := _photo(page, name):
            return photo
    return _nearby_photo(session, name, f"{latitude}|{longitude}", "10000", "500")
