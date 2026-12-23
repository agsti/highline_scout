import json
from pathlib import Path

from highliner.core.localized_slugs import (
    SLUGS_PATH,
    canonical_country_path,
    canonical_public_path,
    collection_path,
    country_id_from_slug,
    load_slugs,
    map_path,
    public_country_slug,
    public_region_slug,
    region_id_from_slug,
)

_REPO = Path(__file__).resolve().parents[2]


def test_shared_slug_json_is_the_canonical_source() -> None:
    payload = json.loads(SLUGS_PATH.read_text(encoding="utf-8"))
    assert payload == load_slugs()
    assert payload["routes"]["ca"] == ["mapa", "colleccions"]
    assert payload["collection_slugs"]["exposure"][2] == "most-exposed"
    assert payload["country_slugs"]["spain"] == ["espanya", "espana", "spain"]
    assert payload["country_slugs"]["austria"] == ["austria", "austria", "austria"]
    assert payload["country_slugs"]["canada"] == ["canada", "canada", "canada"]
    assert payload["country_slugs"]["malta"] == ["malta", "malta", "malta"]
    assert payload["region_slugs"]["spain"]["catalonia"][0] == "catalunya"
    assert payload["region_slugs"]["french_polynesia"]["bora_bora"][2] == "bora-bora"
    assert payload["region_slugs"]["malta"]["malta"][2] == "malta"
    frontend = (_REPO / "frontend" / "src" / "lib" / "placeSlugs.ts").read_text()
    routes = (_REPO / "frontend" / "src" / "lib" / "mapPath.ts").read_text()
    assert "localized_slugs.json" in frontend
    assert "localized_slugs.json" in routes
    assert "COUNTRY_SLUGS: PlaceSlugs = {" not in frontend


def test_docker_build_copies_shared_slugs_into_frontend_and_runtime() -> None:
    dockerfile = (_REPO / "Dockerfile").read_text()
    copy_line = (
        "COPY highliner/core/localized_slugs.json "
        "/app/highliner/core/localized_slugs.json"
    )
    assert copy_line in dockerfile
    frontend_stage, runtime = dockerfile.split("FROM python:3.12-slim-bookworm\n", 1)
    assert copy_line in frontend_stage
    assert "COPY highliner ./highliner" in runtime
    vite = (_REPO / "frontend" / "vite.config.ts").read_text()
    assert "repoRoot" in vite
    assert collection_path("en", "spain", "exposure", "catalonia") == (
        "/en/map/spain/collections/most-exposed/catalonia"
    )


def test_public_country_slugs_round_trip_listed_and_unlisted_ids() -> None:
    cases = (
        ("united_kingdom", "united-kingdom"),
        ("united_states", "united-states"),
        ("french_polynesia", "french-polynesia"),
        ("new_country", "new-country"),
        ("canada", "canada"),
    )
    for country_id, slug in cases:
        assert public_country_slug(country_id) == slug
        assert country_id_from_slug(slug) == country_id
        assert country_id_from_slug(country_id) == country_id
        assert map_path(country_id) == f"/map/{slug}"
        assert canonical_country_path(f"/map/{country_id}") == f"/map/{slug}"
        assert canonical_country_path(f"/map/{slug}") == f"/map/{slug}"

    assert public_country_slug("united_kingdom", "ca") == "regne-unit"
    assert country_id_from_slug("regne-unit", "ca") == "united_kingdom"
    assert collection_path("en", "united_kingdom", "exposure", "england") == (
        "/en/map/united-kingdom/collections/most-exposed/england"
    )
    assert collection_path("en", "new_country", "exposure", "north") == (
        "/en/map/new-country/collections/most-exposed/north"
    )
    assert canonical_country_path(
        "/en/map/united_kingdom/collections/most-exposed/england"
    ) == "/en/map/united-kingdom/collections/most-exposed/england"
    assert canonical_country_path(
        "/ca/mapa/united_kingdom/colleccions/mes-exposats/england"
    ) == "/ca/mapa/regne-unit/colleccions/mes-exposats/england"


def test_public_region_slugs_round_trip_listed_and_unlisted_ids() -> None:
    assert public_region_slug("bora_bora", "french_polynesia") == "bora-bora"
    assert region_id_from_slug("bora-bora", "french_polynesia") == "bora_bora"
    assert region_id_from_slug("bora_bora", "french_polynesia") == "bora_bora"
    assert public_region_slug("new_region", "new_country") == "new-region"
    assert region_id_from_slug("new-region", "new_country") == "new_region"
    assert collection_path(
        "en", "french_polynesia", "exposure", "bora_bora",
    ) == "/en/map/french-polynesia/collections/most-exposed/bora-bora"
    assert canonical_public_path(
        "/en/map/french-polynesia/collections/most-exposed/bora_bora"
    ) == "/en/map/french-polynesia/collections/most-exposed/bora-bora"
    assert canonical_public_path("/map/spain/") == "/map/spain"
    assert canonical_public_path("/") == "/"
