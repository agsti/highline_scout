import json
import re
import sqlite3
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from highliner.etls.collections.snapshot import _SCHEMA
from highliner.server import app as app_module

_HREF_RE = re.compile(r'<a\s[^>]*href="([^"]+)"', re.IGNORECASE)
_SITEMAP_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}


class _TextCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[str] = []
        self.hrefs: list[str] = []
        self.h1: list[str] = []
        self._h1 = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        values = dict(attrs)
        if tag == "a" and values.get("href"):
            self.hrefs.append(values["href"] or "")
        if tag == "h1":
            self._h1 = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "h1":
            self._h1 = False

    def handle_data(self, data: str) -> None:
        if self._h1:
            self.h1.append(data)


def _write_shell(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text(
        "<!doctype html><html lang=\"en\"><head><title>Shell</title>"
        "<link rel=\"stylesheet\" href=\"/assets/app.css\">"
        "<script type=\"module\" src=\"/assets/app.js\"></script></head>"
        "<body><div id=\"root\"></div></body></html>"
    )


def _write_country(data_dir: Path, country: str, region: str = "catalonia") -> Path:
    region_dir = data_dir / country / region
    region_dir.mkdir(parents=True)
    (region_dir / "grid.json").write_text(
        json.dumps({"bbox": [0, 0, 300, 300], "chunk_m": 10000.0})
    )
    return data_dir / country


def _write_collections(
    country_dir: Path, snapshot_id: str,
    rows: list[tuple[str, str, str, dict[str, str]]],
    zones: list[tuple[str, str, int, str, dict[str, object]]] | None = None,
) -> None:
    db_path = country_dir / "collections.sqlite3"
    if db_path.exists():
        db_path.unlink()
    with sqlite3.connect(db_path) as db:
        db.executescript(_SCHEMA)
        db.execute("INSERT INTO snapshot VALUES (?)", (snapshot_id,))
        db.executemany(
            "INSERT INTO collection VALUES (?, ?, ?, 1, 42, NULL, ?)",
            [
                (kind, region, name, json.dumps(names, ensure_ascii=False))
                for kind, region, name, names in rows
            ],
        )
        if zones:
            db.executemany(
                "INSERT INTO collection_zone VALUES (?, ?, ?, ?, ?)",
                [
                    (kind, region, position, zone_id, json.dumps(feature))
                    for kind, region, position, zone_id, feature in zones
                ],
            )


def _client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    _write_shell(tmp_path)
    monkeypatch.setattr(app_module, "_frontend_dir", lambda: tmp_path)
    return TestClient(app_module.create_app(data_dir=tmp_path))


def _parse(html: str) -> _TextCollector:
    parser = _TextCollector()
    parser.feed(html)
    return parser


def _seed(tmp_path: Path) -> None:
    spain = _write_country(tmp_path, "spain")
    (spain / "display_name").write_text('Spain <script>"', encoding="utf-8")
    _write_collections(
        spain, "a" * 64,
        [
            (
                "exposure", "catalonia", "Catalonia",
                {
                    "ca": "Els spots més exposats de Catalunya",
                    "es": "Los spots más expuestos de Cataluña",
                    "en": 'The most exposed spots in Catalonia <script>',
                },
            ),
            (
                "rivers", "catalonia", "Rivers",
                {
                    "ca": "Spots prop de rius a Catalunya",
                    "es": "Spots cerca de ríos en Cataluña",
                    "en": "Spots near rivers in Catalonia",
                },
            ),
        ],
        zones=[(
            "exposure", "catalonia", 1, "zone-a",
            {"properties": {"height_max": 120}},
        )],
    )
    france = _write_country(tmp_path, "france", "bretagne")
    _write_collections(france, "b" * 64, [(
        "exposure", "bretagne", "Bretagne",
        {"en": "The most exposed spots in Brittany"},
    )])


def test_public_html_includes_semantic_crawlable_content(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed(tmp_path)
    client = _client(tmp_path, monkeypatch)

    home = client.get("/")
    assert home.status_code == 200
    assert home.headers["cache-control"] == "no-cache"
    assert "https://highlinescout.com/social-card.jpg" in home.text
    assert "social-card.png" not in home.text
    assert "<h1>Highline Scout</h1>" in home.text
    assert "potential highline spots to scout" in home.text
    assert 'href="/ca/how-it-works"' in home.text
    assert 'href="/map/spain"' in home.text
    assert 'href="/map/france"' in home.text
    assert "Spain &lt;script&gt;\"" in home.text
    assert "Spain <script>" not in home.text
    assert 'href="/en/map/spain/collections/most-exposed/catalonia"' in home.text
    assert "<noscript>" in home.text
    assert 'id="root"></div>' not in home.text

    how = client.get("/ca/how-it-works")
    assert how.status_code == 200
    assert "<h1>Com funciona:" in how.text
    assert "El procés" in how.text
    assert 'href="/"' in how.text
    assert 'href="/en/how-it-works"' in how.text
    assert 'href="/es/how-it-works"' in how.text
    assert 'href="/map/spain"' in how.text

    mapped = client.get("/map/spain")
    assert mapped.status_code == 200
    assert "<h1>Spain &lt;script&gt;\" highline scouting map</h1>" in mapped.text
    assert 'href="/"' in mapped.text
    assert 'href="/en/map/spain/collections/most-exposed/catalonia"' in mapped.text
    assert 'href="/en/map/spain/collections/near-rivers/catalonia"' in mapped.text
    assert 'href="/map/france"' in mapped.text
    assert "2 ranked collections" in mapped.text

    collection = client.get("/ca/mapa/espanya/colleccions/mes-exposats/catalunya")
    parsed = _parse(collection.text)
    assert parsed.h1 == ["Els spots més exposats de Catalunya"]
    assert "/" in parsed.hrefs
    assert "/map/spain" in parsed.hrefs
    assert "/ca/mapa/espanya/colleccions/prop-de-rius/catalunya" in parsed.hrefs
    assert "/es/mapa/espana/colecciones/mas-expuestos/cataluna" in parsed.hrefs
    assert "/en/map/spain/collections/most-exposed/catalonia" in parsed.hrefs
    assert "1 ranked zones." in collection.text
    assert "Zone 1: 120 m" in collection.text
    assert "The most exposed spots in Catalonia <script>" not in collection.text
    assert "zone-a" not in "".join(parsed.hrefs)


def test_sitemap_country_and_collection_urls_are_internally_linked(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed(tmp_path)
    client = _client(tmp_path, monkeypatch)
    sitemap = ElementTree.fromstring(client.get("/sitemap.xml").text)
    locs = [
        node.text or ""
        for node in sitemap.findall("sm:url/sm:loc", _SITEMAP_NS)
    ]
    wanted = {
        urlparse(loc).path for loc in locs
        if urlparse(loc).path.startswith("/map/")
        or "/collections/" in urlparse(loc).path
        or "/colleccions/" in urlparse(loc).path
        or "/colecciones/" in urlparse(loc).path
    }
    found: set[str] = set()
    pending = ["/"]
    seen: set[str] = set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        html = client.get(path).text
        for href in _HREF_RE.findall(html):
            if href.startswith("http"):
                href = urlparse(href).path
            if not href.startswith("/"):
                continue
            found.add(href)
            if href not in seen and (
                href == "/"
                or href.endswith("/how-it-works")
                or href.startswith("/map/")
                or href.startswith("/ca/")
                or href.startswith("/es/")
                or href.startswith("/en/")
            ):
                pending.append(href)
    missing = sorted(wanted - found)
    assert missing == []


def test_ssr_links_use_canonical_hyphenated_slugs(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    country = _write_country(tmp_path, "french_polynesia", "bora_bora")
    _write_collections(country, "c" * 64, [(
        "exposure", "bora_bora", "Bora Bora",
        {"en": "The most exposed spots in Bora Bora"},
    )])
    client = _client(tmp_path, monkeypatch)

    home = client.get("/").text
    assert 'href="/map/french-polynesia"' in home
    assert 'href="/map/french_polynesia"' not in home
    assert (
        'href="/en/map/french-polynesia/collections/most-exposed/bora-bora"'
        in home
    )
    assert "bora_bora" not in home
    assert 'href="/map/french-polynesia/"' not in home

    mapped = client.get("/map/french-polynesia")
    assert mapped.status_code == 200
    assert mapped.headers["cache-control"] == "no-cache"
    assert (
        'href="/en/map/french-polynesia/collections/most-exposed/bora-bora"'
        in mapped.text
    )


def test_missing_public_pages_stay_noindex_404_without_ssr_body(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed(tmp_path)
    client = _client(tmp_path, monkeypatch)
    for path in (
        "/map/missing-land",
        "/en/map/spain/collections/most-exposed/not-a-region",
    ):
        response = client.get(path)
        assert response.status_code == 404
        assert response.headers["cache-control"] == "no-cache"
        assert 'name="robots" content="noindex"' in response.text
        assert "<h1>Highline Scout</h1>" not in response.text
        assert "highline scouting map" not in response.text
        assert 'id="root"><div class="ssr-fallback"' not in response.text
