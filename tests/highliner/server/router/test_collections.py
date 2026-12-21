import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from highliner.etls.collections.enrichment import SCHEMA
from highliner.etls.collections.snapshot import _SCHEMA
from highliner.server.app import create_app

_SNAPSHOT_ID = "a" * 64


def test_collections_list_by_name_and_page_zones_with_matching_enrichment(
    tmp_path: Path,
) -> None:
    country = tmp_path / "spain"
    country.mkdir()
    with sqlite3.connect(country / "collections.sqlite3") as db:
        db.executescript(_SCHEMA)
        db.execute("INSERT INTO snapshot VALUES (?)", (_SNAPSHOT_ID,))
        db.executemany("INSERT INTO collection VALUES (?, ?, ?, 1, 42, NULL, '{}')", [
            ("exposure", "a", "Zebra"),
            ("exposure", "z", "alpha"),
        ])
        db.executemany(
            "INSERT INTO collection_zone VALUES ('exposure', 'z', ?, ?, ?)",
            [
                (1, "zone-a", '{"properties":{"restriction_layers":["enp"]}}'),
                (2, "zone-b", '{"properties":{"restriction_layers":[]}}'),
            ],
        )
        db.executescript(SCHEMA)
        db.execute("INSERT INTO enriched_snapshot VALUES (?)", (_SNAPSHOT_ID,))
        db.execute(
            "INSERT INTO collection_cover VALUES "
            "('exposure', 'z', ?, 'photo', 'source', 'creator', 'license', 'link')",
            (_SNAPSHOT_ID,),
        )
        db.execute(
            "INSERT INTO zone_place VALUES (?, 1, 'Gorge', 'GRGE', 100, 'source')",
            ("zone-a",),
        )
    # The reader uses only the unified file, even if a legacy file still exists.
    (country / "collections-enrichment.sqlite3").write_text("legacy file")
    client = TestClient(create_app(tmp_path))
    listing = client.get("/collections").json()["collections"]
    assert [item["name"] for item in listing] == ["alpha", "Zebra"]
    assert listing[0]["image"]["image_creator"] == "creator"
    assert client.get("/collections?country=france").json() == {"collections": []}
    assert client.get("/collections", params={"country": ".."}).status_code == 422

    path = "/collections/exposure/z"
    response = client.get(path, params={"limit": 1})
    assert response.status_code == 200
    first = response.json()
    assert [zone["id"] for zone in first["zones"]] == ["zone-a"]
    assert first["zones"][0]["enrichment"]["name"] == "Gorge"
    assert first["zones"][0]["zone"]["properties"]["restriction_layers"] == ["enp"]
    cursor = first["next_cursor"]
    assert cursor == f"{_SNAPSHOT_ID}:1"
    second = client.get(path, params={"cursor": cursor, "limit": 1}).json()
    assert [zone["id"] for zone in second["zones"]] == ["zone-b"]
    assert second["zones"][0]["zone"]["properties"]["restriction_layers"] == []
    assert second["next_cursor"] is None
    assert client.get(f"{path}/zone-a").json() == first["zones"][0]
    assert client.get(f"{path}/zone-b").json() == second["zones"][0]
    assert client.get(f"{path}/missing").status_code == 404
    assert client.get("/collections/exposure/a/zone-a").status_code == 404
    assert client.get("/collections/exposure/a").json()["zones"] == []
    assert client.get("/collections/exposure/missing").status_code == 404

    with sqlite3.connect(country / "collections.sqlite3") as db:
        db.execute("UPDATE snapshot SET snapshot_id = ?", ("b" * 64,))
    assert client.get(path, params={"cursor": cursor}).status_code == 409
    refreshed = client.get(path).json()
    assert refreshed["image"] is None
    assert refreshed["zones"][0]["enrichment"] is None


def test_exclude_in_restriction_filters_before_pagination(tmp_path: Path) -> None:
    country = tmp_path / "spain"
    country.mkdir()
    with sqlite3.connect(country / "collections.sqlite3") as db:
        db.executescript(_SCHEMA)
        db.execute("INSERT INTO snapshot VALUES (?)", (_SNAPSHOT_ID,))
        db.execute(
            "INSERT INTO collection VALUES ('exposure', 'z', 'Z', 1, 42, NULL, '{}')",
        )
        db.executemany(
            "INSERT INTO collection_zone VALUES ('exposure', 'z', ?, ?, ?)",
            [
                (1, "zone-a", '{"properties":{"restriction_layers":["enp","zec"]}}'),
                (2, "zone-b", '{"properties":{"restriction_layers":[]}}'),
                (3, "zone-c", '{"properties":{"restriction_layers":["zepa"]}}'),
                (4, "zone-d", '{}'),
            ],
        )
    with TestClient(create_app(tmp_path)) as client:
        path = "/collections/exposure/z"
        filters = [("exclude_in_restriction", "enp,zec"),
                   ("exclude_in_restriction", "zepa"), ("limit", "1")]
        first = client.get(path, params=filters).json()
        assert [zone["id"] for zone in first["zones"]] == ["zone-b"]
        second = client.get(
            path, params=[*filters, ("cursor", first["next_cursor"])],
        ).json()
        assert [zone["id"] for zone in second["zones"]] == ["zone-d"]
        assert second["next_cursor"] is None
        only_enp = client.get(path, params={"exclude_in_restriction": "enp"}).json()
        assert [zone["id"] for zone in only_enp["zones"]] == [
            "zone-b", "zone-c", "zone-d",
        ]


def test_exposure_caps_total_after_restriction_filtering(tmp_path: Path) -> None:
    country = tmp_path / "spain"
    country.mkdir()
    with sqlite3.connect(country / "collections.sqlite3") as db:
        db.executescript(_SCHEMA)
        db.execute("INSERT INTO snapshot VALUES (?)", (_SNAPSHOT_ID,))
        db.execute(
            "INSERT INTO collection VALUES ('exposure', 'z', 'Z', 1, 42, NULL, '{}')",
        )
        db.executemany(
            "INSERT INTO collection_zone VALUES ('exposure', 'z', ?, ?, ?)",
            [
                (position, f"zone-{position}",
                 '{"properties":{"restriction_layers":["enp"]}}'
                 if position <= 20 else '{}')
                for position in range(1, 131)
            ],
        )

    with TestClient(create_app(tmp_path)) as client:
        path = "/collections/exposure/z"
        unfiltered = client.get(path, params={"limit": 100}).json()
        assert [zone["position"] for zone in unfiltered["zones"]] == list(range(1, 101))
        assert unfiltered["next_cursor"] is None

        params = {"exclude_in_restriction": "enp", "limit": 60}
        first = client.get(path, params=params).json()
        assert [zone["position"] for zone in first["zones"]] == list(range(21, 81))
        second = client.get(
            path, params={**params, "cursor": first["next_cursor"]},
        ).json()
        assert [zone["position"] for zone in second["zones"]] == list(range(81, 121))
        assert second["next_cursor"] is None
