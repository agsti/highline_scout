import json
from pathlib import Path

from highliner.core.localized_slugs import SLUGS_PATH, collection_path, load_slugs

_REPO = Path(__file__).resolve().parents[2]


def test_shared_slug_json_is_the_canonical_source() -> None:
    payload = json.loads(SLUGS_PATH.read_text(encoding="utf-8"))
    assert payload == load_slugs()
    assert payload["routes"]["ca"] == ["mapa", "colleccions"]
    assert payload["collection_slugs"]["exposure"][2] == "most-exposed"
    assert payload["country_slugs"]["spain"] == ["espanya", "espana", "spain"]
    assert payload["region_slugs"]["spain"]["catalonia"][0] == "catalunya"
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
