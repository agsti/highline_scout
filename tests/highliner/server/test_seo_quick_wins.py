import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from highliner.etls.collections.snapshot import _SCHEMA
from highliner.server import app as app_module

_REPO = Path(__file__).resolve().parents[3]


def _write_shell(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text(
        "<!doctype html><html lang=\"en\"><head><title>Shell</title></head>"
        "<body><div id=\"root\"></div></body></html>"
    )
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "index-abc123.js").write_text("console.log('asset')")


def _write_country(data_dir: Path, country: str, region: str) -> Path:
    region_dir = data_dir / country / region
    region_dir.mkdir(parents=True)
    (region_dir / "grid.json").write_text(
        json.dumps({"bbox": [0, 0, 300, 300], "chunk_m": 10000.0})
    )
    return data_dir / country


def _write_collection_with_zones(
    country_dir: Path, kind: str, region: str, name: str,
    zones: list[tuple[str, float, float]],
) -> None:
    db_path = country_dir / "collections.sqlite3"
    with sqlite3.connect(db_path) as db:
        db.executescript(_SCHEMA)
        db.execute("INSERT INTO snapshot VALUES (?)", ("a" * 64,))
        db.execute(
            "INSERT INTO collection VALUES (?, ?, ?, 1, 42, NULL, ?)",
            (kind, region, name, json.dumps({"en": name})),
        )
        db.executemany(
            "INSERT INTO collection_zone VALUES (?, ?, ?, ?, ?)",
            [
                (kind, region, index, zone_id, json.dumps({
                    "properties": {
                        "height_max": exposure, "length_max": length,
                    },
                }))
                for index, (zone_id, exposure, length) in enumerate(zones, 1)
            ],
        )


def _client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    _write_shell(tmp_path)
    monkeypatch.setattr(app_module, "_frontend_dir", lambda: tmp_path)
    return TestClient(app_module.create_app(data_dir=tmp_path))


def test_unknown_public_pages_return_html_noindex_404(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spain = _write_country(tmp_path, "spain", "catalonia")
    _write_collection_with_zones(
        spain, "exposure", "catalonia", "Catalonia", [("zone-a", 120.4, 80.0)],
    )
    client = _client(tmp_path, monkeypatch)

    for path in (
        "/map/missing-land",
        "/en/map/spain/collections/most-exposed/not-a-region",
        "/unknown-path",
    ):
        response = client.get(path)
        assert response.status_code == 404
        assert "text/html" in response.headers["content-type"]
        assert 'name="robots" content="noindex"' in response.text
        assert '{"detail":"Not Found"}' not in response.text

    valid = client.get("/map/spain")
    assert valid.status_code == 200
    collection = client.get("/en/map/spain/collections/most-exposed/catalonia")
    assert collection.status_code == 200


def test_trailing_slash_redirects_preserve_query_strings(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_country(tmp_path, "spain", "catalonia")
    client = _client(tmp_path, monkeypatch)
    for path, canonical in (
        ("/en/how-it-works/", "/en/how-it-works"),
        ("/ca/how-it-works/", "/ca/how-it-works"),
        ("/map/spain/", "/map/spain"),
    ):
        response = client.get(
            f"{path}?lat=41.5&lng=1.8", follow_redirects=False,
        )
        assert response.status_code == 301
        assert response.headers["location"].endswith(
            f"{canonical}?lat=41.5&lng=1.8"
        )
    home = client.get("/", follow_redirects=False)
    assert home.status_code == 200


def test_map_and_collection_descriptions_use_snapshot_data(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spain = _write_country(tmp_path, "spain", "catalonia")
    _write_country(tmp_path, "spain", "aragon")
    _write_collection_with_zones(
        spain, "exposure", "catalonia", "The most exposed spots in Catalonia",
        [("zone-a", 356.2, 300.0), ("zone-b", 120.0, 180.5)],
    )
    client = _client(tmp_path, monkeypatch)

    home = client.get("/")
    methodology = client.get("/en/how-it-works")
    assert home.status_code == 200
    assert methodology.status_code == 200
    home_desc = "Scout potential highline zones from lidar terrain"
    method_desc = "Learn how Highline Scout finds cliff anchors"
    assert home_desc in home.text
    assert method_desc in methodology.text
    assert home_desc not in methodology.text

    mapped = client.get("/map/spain")
    assert mapped.status_code == 200
    assert "2 mapped regions" in mapped.text
    assert "2 ranked scouting zones" in mapped.text
    assert "356 m" in mapped.text

    collection = client.get("/en/map/spain/collections/most-exposed/catalonia")
    assert collection.status_code == 200
    assert "2 zones" in collection.text
    assert "2 ranked highline scouting zones in Catalonia" in collection.text
    assert "356 m" in collection.text
    assert "300 m" in collection.text
    assert (
        "The most exposed spots in Catalonia. Potential highline"
        not in collection.text
    )


def test_legacy_underscore_region_slugs_redirect_to_hyphenated_urls(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    country = _write_country(tmp_path, "french_polynesia", "bora_bora")
    _write_collection_with_zones(
        country, "exposure", "bora_bora", "Bora Bora", [("zone-a", 90.0, 70.0)],
    )
    client = _client(tmp_path, monkeypatch)
    legacy = (
        "/en/map/french-polynesia/collections/most-exposed/bora_bora"
        "?lat=-16.5&lng=-151.7"
    )
    redirected = client.get(legacy, follow_redirects=False)
    assert redirected.status_code == 301
    assert redirected.headers["location"].endswith(
        "/en/map/french-polynesia/collections/most-exposed/bora-bora"
        "?lat=-16.5&lng=-151.7"
    )
    canonical = client.get(
        "/en/map/french-polynesia/collections/most-exposed/bora-bora"
    )
    assert canonical.status_code == 200
    assert (
        'rel="canonical" href="https://highlinescout.com/en/map/'
        'french-polynesia/collections/most-exposed/bora-bora"'
    ) in canonical.text
    sitemap = client.get("/sitemap.xml").text
    assert "bora-bora" in sitemap
    assert "bora_bora" not in sitemap


def test_cache_headers_for_hashed_assets_and_public_html(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_country(tmp_path, "spain", "catalonia")
    client = _client(tmp_path, monkeypatch)
    asset = client.get("/assets/index-abc123.js")
    assert asset.status_code == 200
    assert asset.headers["cache-control"] == (
        "public, max-age=31536000, immutable"
    )
    for path in ("/", "/en/how-it-works", "/map/spain"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-cache"


def test_social_card_jpeg_is_small_and_referenced() -> None:
    image = _REPO / "frontend" / "public" / "social-card.jpg"
    assert image.is_file()
    assert not (_REPO / "frontend" / "public" / "social-card.png").exists()
    assert image.stat().st_size < 200_000
    data = image.read_bytes()
    assert data[:2] == b"\xff\xd8"
    index_html = (_REPO / "frontend" / "index.html").read_text()
    assert "https://highlinescout.com/social-card.jpg" in index_html
    assert "social-card.png" not in index_html
