import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from highliner.server import app as app_module


def _write_shell(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text(
        "<!doctype html><html lang=\"en\"><head><title>Shell</title></head>"
        "<body><div id=\"root\"></div></body></html>"
    )


def _write_country(data_dir: Path, country: str, region: str) -> None:
    region_dir = data_dir / country / region
    region_dir.mkdir(parents=True)
    (region_dir / "grid.json").write_text(
        json.dumps({"bbox": [0, 0, 300, 300], "chunk_m": 10000.0})
    )


def _client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    _write_shell(tmp_path)
    monkeypatch.setattr(app_module, "_frontend_dir", lambda: tmp_path)
    return TestClient(app_module.create_app(data_dir=tmp_path))


@pytest.mark.parametrize(
    ("legacy", "canonical"),
    [
        ("united_kingdom", "united-kingdom"),
        ("united_states", "united-states"),
        ("french_polynesia", "french-polynesia"),
        ("new_country", "new-country"),
    ],
)
def test_underscore_map_urls_redirect_permanently(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        legacy: str, canonical: str) -> None:
    client = _client(tmp_path, monkeypatch)
    response = client.get(
        f"/map/{legacy}?lat=51.5&lng=-0.1&z=8", follow_redirects=False,
    )
    assert response.status_code == 301
    location = response.headers["location"]
    assert location.endswith(f"/map/{canonical}?lat=51.5&lng=-0.1&z=8")

    head = client.head(f"/map/{legacy}", follow_redirects=False)
    assert head.status_code == 301
    assert head.headers["location"].endswith(f"/map/{canonical}")


@pytest.mark.parametrize(
    ("country_id", "slug", "region"),
    [
        ("united_kingdom", "united-kingdom", "england"),
        ("united_states", "united-states", "utah"),
        ("french_polynesia", "french-polynesia", "tahiti"),
        ("new_country", "new-country", "north"),
    ],
)
def test_hyphenated_map_urls_render_internal_country_metadata(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        country_id: str, slug: str, region: str) -> None:
    _write_country(tmp_path, country_id, region)
    (tmp_path / country_id / "display_name").write_text(
        country_id.replace("_", " ").title(), encoding="utf-8",
    )
    client = _client(tmp_path, monkeypatch)
    response = client.get(f"/map/{slug}")
    assert response.status_code == 200
    canonical = f"https://highlinescout.com/map/{slug}"
    assert f'rel="canonical" href="{canonical}"' in response.text
    for lang in ("ca", "es", "en", "x-default"):
        assert (
            f'<link rel="alternate" hreflang="{lang}" href="{canonical}">'
            in response.text
        )
    label = country_id.replace("_", " ").title()
    assert (
        f"<title>{label} highline map · 1 mapped region | Highline Scout</title>"
        in response.text
    )


def test_internal_country_ids_still_serve_api_lookups(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_country(tmp_path, "united_kingdom", "england")
    _write_country(tmp_path, "new_country", "north")
    client = _client(tmp_path, monkeypatch)

    countries = client.get("/countries").json()["countries"]
    assert {entry["id"] for entry in countries} == {
        "united_kingdom", "new_country",
    }

    uk_regions = client.get(
        "/regions", params={"country": "united_kingdom"},
    ).json()["regions"]
    assert [(row["name"], row["country"]) for row in uk_regions] == [
        ("england", "united_kingdom"),
    ]
    hyphen_regions = client.get(
        "/regions", params={"country": "united-kingdom"},
    ).json()["regions"]
    assert hyphen_regions == []

    zones = client.get(
        "/zones",
        params={
            "country": "united_kingdom",
            "bbox": "0,0,300,300",
            "min_len": 20,
            "max_len": 150,
            "min_exposure": 30,
        },
    )
    assert zones.status_code == 200
