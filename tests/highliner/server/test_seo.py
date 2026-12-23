import json
import sqlite3
from pathlib import Path
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from highliner.etls.collections.snapshot import _SCHEMA
from highliner.server import app as app_module
from highliner.server.repositories import collections as collections_repo

_SITEMAP_NS = {
    "sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
    "xhtml": "http://www.w3.org/1999/xhtml",
}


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


def _client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    _write_shell(tmp_path)
    monkeypatch.setattr(app_module, "_frontend_dir", lambda: tmp_path)
    return TestClient(app_module.create_app(data_dir=tmp_path))


def _parse_sitemap(xml: str) -> ElementTree.Element:
    return ElementTree.fromstring(xml)


def test_sitemap_includes_maps_and_localized_collections(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spain = _write_country(tmp_path, "spain")
    (spain / "display_name").write_text("Spain & Co", encoding="utf-8")
    _write_collections(spain, "a" * 64, [(
        "exposure", "catalonia", "The most exposed spots in Catalonia",
        {
            "ca": "Els spots més exposats de Catalunya",
            "es": "Los spots más expuestos de Cataluña",
            "en": "The most exposed spots in Catalonia",
        },
    )])
    _write_country(tmp_path, "france")
    client = _client(tmp_path, monkeypatch)

    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=3600"
    root = _parse_sitemap(response.text)
    assert root.tag == "{http://www.sitemaps.org/schemas/sitemap/0.9}urlset"
    locs = [node.text for node in root.findall("sm:url/sm:loc", _SITEMAP_NS)]
    assert "https://highlinescout.com/" in locs
    assert "https://highlinescout.com/en/how-it-works" in locs
    assert "https://highlinescout.com/map/spain" in locs
    assert "https://highlinescout.com/map/france" in locs
    spain_map = next(
        node for node in root.findall("sm:url", _SITEMAP_NS)
        if (loc := node.find("sm:loc", _SITEMAP_NS)) is not None
        and loc.text == "https://highlinescout.com/map/spain"
    )
    spain_hrefs = {
        link.get("hreflang"): link.get("href")
        for link in spain_map.findall("xhtml:link", _SITEMAP_NS)
    }
    assert spain_hrefs == {
        "ca": "https://highlinescout.com/map/spain",
        "es": "https://highlinescout.com/map/spain",
        "en": "https://highlinescout.com/map/spain",
        "x-default": "https://highlinescout.com/map/spain",
    }
    catalonia = (
        "https://highlinescout.com/ca/mapa/espanya/colleccions/"
        "mes-exposats/catalunya"
    )
    assert catalonia in locs
    assert (
        "https://highlinescout.com/en/map/spain/collections/"
        "most-exposed/catalonia"
    ) in locs
    assert all("/zone-" not in (loc or "") for loc in locs)
    assert "catalonia/zone" not in response.text

    collection_url = next(
        node for node in root.findall("sm:url", _SITEMAP_NS)
        if (loc := node.find("sm:loc", _SITEMAP_NS)) is not None
        and loc.text == catalonia
    )
    hrefs = {
        link.get("hreflang"): link.get("href")
        for link in collection_url.findall("xhtml:link", _SITEMAP_NS)
    }
    english = hrefs["en"]
    assert hrefs["ca"] == catalonia
    assert english is not None
    assert english.endswith("/en/map/spain/collections/most-exposed/catalonia")
    assert hrefs["x-default"] == english

    methodology = next(
        node for node in root.findall("sm:url", _SITEMAP_NS)
        if (loc := node.find("sm:loc", _SITEMAP_NS)) is not None
        and loc.text == "https://highlinescout.com/ca/how-it-works"
    )
    method_hrefs = {
        link.get("hreflang"): link.get("href")
        for link in methodology.findall("xhtml:link", _SITEMAP_NS)
    }
    assert method_hrefs["x-default"] == "https://highlinescout.com/en/how-it-works"

    head = client.head("/sitemap.xml")
    assert head.status_code == 200
    assert head.headers["cache-control"] == "public, max-age=3600"


def test_sitemap_cache_invalidates_when_snapshot_or_countries_change(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spain = _write_country(tmp_path, "spain")
    _write_collections(spain, "a" * 64, [(
        "exposure", "catalonia", "Catalonia", {"en": "Catalonia"},
    )])
    client = _client(tmp_path, monkeypatch)
    first = client.get("/sitemap.xml").text
    assert "/map/france" not in first
    assert "most-exposed/catalonia" in first

    _write_collections(spain, "b" * 64, [(
        "rivers", "catalonia", "Rivers", {"en": "Rivers"},
    )])
    second = client.get("/sitemap.xml").text
    assert "near-rivers/catalonia" in second
    assert "most-exposed/catalonia" not in second

    _write_country(tmp_path, "france")
    third = client.get("/sitemap.xml").text
    assert "https://highlinescout.com/map/france" in third


def _collection_table_queries(queries: list[str]) -> list[str]:
    return [
        sql for sql in queries
        if "FROM collection" in sql and "FROM collection_" not in sql
    ]


def _snapshot_id_queries(queries: list[str]) -> list[str]:
    return [sql for sql in queries if "FROM snapshot" in sql]


def test_sitemap_cache_hit_reads_snapshot_id_without_collection_rows(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spain = _write_country(tmp_path, "spain")
    _write_collections(spain, "a" * 64, [(
        "exposure", "catalonia", "Catalonia", {"en": "Catalonia"},
    )])
    france = _write_country(tmp_path, "france", "bretagne")
    _write_collections(france, "b" * 64, [(
        "rivers", "bretagne", "Bretagne", {"en": "Bretagne"},
    )])
    queries: list[str] = []
    real_open = collections_repo._open

    def tracking_open(path: Path) -> sqlite3.Connection:
        db = real_open(path)
        db.set_trace_callback(queries.append)
        return db

    monkeypatch.setattr(collections_repo, "_open", tracking_open)
    client = _client(tmp_path, monkeypatch)

    miss = client.get("/sitemap.xml")
    assert miss.status_code == 200
    assert "most-exposed/catalonia" in miss.text
    assert "near-rivers/brittany" in miss.text
    miss_collection_queries = _collection_table_queries(queries)
    assert len(miss_collection_queries) == 2

    queries.clear()
    hit = client.get("/sitemap.xml")
    assert hit.status_code == 200
    assert hit.text == miss.text
    assert _snapshot_id_queries(queries)
    assert _collection_table_queries(queries) == []


def test_sitemap_escapes_xml_and_encodes_country_ids(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    country = _write_country(tmp_path, "united_kingdom", "england")
    _write_collections(country, "c" * 64, [(
        "exposure", "england", "England <spots>",
        {"en": "England <spots> & more"},
    )])
    client = _client(tmp_path, monkeypatch)
    xml = client.get("/sitemap.xml").text
    _parse_sitemap(xml)
    assert "https://highlinescout.com/map/united-kingdom" in xml
    assert "https://highlinescout.com/map/united_kingdom" not in xml
    assert "England <spots>" not in xml
    assert (
        "https://highlinescout.com/en/map/united-kingdom/collections/"
        "most-exposed/england"
    ) in xml


def test_robots_allows_map_and_localized_collection_urls(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    robots = _client(tmp_path, monkeypatch).get("/robots.txt").text
    assert "Disallow: /collections" in robots
    for path in (
        "/map/spain",
        "/en/map/spain/collections/most-exposed/catalonia",
        "/ca/mapa/espanya/colleccions/mes-exposats/catalunya",
        "/es/mapa/espana/colecciones/mas-expuestos/cataluna",
    ):
        assert f"Disallow: {path}" not in robots
        assert not path.startswith("/collections")


def test_map_and_collection_shells_render_route_metadata(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spain = _write_country(tmp_path, "spain")
    (spain / "display_name").write_text('Spain <script>"', encoding="utf-8")
    _write_collections(spain, "a" * 64, [(
        "exposure", "catalonia", "Catalonia",
        {
            "ca": "Els spots més exposats de Catalunya",
            "es": "Los spots más expuestos de Cataluña",
            "en": 'The most exposed spots in Catalonia <script>',
        },
    )])
    client = _client(tmp_path, monkeypatch)
    monkeypatch.setenv("VITE_GEOAPIFY_API_KEY", "geo-key")

    mapped = client.get("/map/spain")
    assert mapped.status_code == 200
    assert '<html lang="en">' in mapped.text
    assert (
        "<title>Spain &lt;script&gt;&quot; highline map · 1 mapped region"
        " | Highline Scout</title>"
        in mapped.text
    )
    assert "1 mapped region" in mapped.text
    assert 'name="description"' in mapped.text
    assert 'rel="canonical" href="https://highlinescout.com/map/spain"' in mapped.text
    for alternate_lang in ("ca", "es", "en", "x-default"):
        assert (
            f'<link rel="alternate" hreflang="{alternate_lang}" '
            'href="https://highlinescout.com/map/spain">'
        ) in mapped.text
    assert 'name="highliner-geoapify-key" content="geo-key"' in mapped.text
    assert 'property="og:image"' in mapped.text
    assert 'name="twitter:card"' in mapped.text
    assert "ICGC" not in mapped.text
    assert "MITECO" not in mapped.text

    collection = client.get("/ca/mapa/espanya/colleccions/mes-exposats/catalunya")
    assert collection.status_code == 200
    assert '<html lang="ca">' in collection.text
    assert (
        "<title>Els spots més exposats de Catalunya | Highline Scout</title>"
        in collection.text
    )
    assert (
        'rel="canonical" href="https://highlinescout.com/ca/mapa/espanya/'
        'colleccions/mes-exposats/catalunya"'
    ) in collection.text
    assert (
        'hreflang="en" href="https://highlinescout.com/en/map/spain/'
        'collections/most-exposed/catalonia"'
    ) in collection.text
    assert 'hreflang="x-default"' in collection.text
    assert 'rel="canonical" href="https://highlinescout.com/"' not in collection.text

    item = client.get("/en/map/spain/collections/most-exposed/catalonia/zone-a")
    assert item.status_code == 200
    assert "The most exposed spots in Catalonia &lt;script&gt;" in item.text
    assert (
        'rel="canonical" href="https://highlinescout.com/en/map/spain/'
        'collections/most-exposed/catalonia/zone-a"'
    ) in item.text

    unknown = client.get("/en/map/missing-land/collections/unknown-kind/nowhere")
    assert unknown.status_code == 404
    assert 'name="robots" content="noindex"' in unknown.text
    assert 'rel="canonical" href="https://highlinescout.com/"' not in unknown.text

    unknown_map = client.get("/map/missing-land")
    assert unknown_map.status_code == 404
    assert 'name="robots" content="noindex"' in unknown_map.text
    assert "text/html" in unknown_map.headers["content-type"]
