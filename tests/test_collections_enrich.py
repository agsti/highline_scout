import json
import sqlite3
from pathlib import Path

import pytest
import requests

from highliner.etls.collections.snapshot import _SCHEMA
from highliner.etls.collections_enrich import enrich_collections
from highliner.etls.services.commons_photos import Photo
from highliner.etls.services.place_context import Gazetteer, Place


def test_enriches_zones_and_uses_first_available_photo_as_cover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot = tmp_path / "collections.sqlite3"
    gorge = json.dumps({"properties": {"center": [1.01, 42.0]}})
    ridge = json.dumps({"properties": {"center": [1.11, 42.0]}})
    with sqlite3.connect(snapshot) as db:
        db.executescript(_SCHEMA)
        db.execute("INSERT INTO snapshot VALUES ('test-snapshot')")
        db.executemany("INSERT INTO collection VALUES (?, ?, ?, 1, 42, NULL, '{}')", [
            ("exposure", "local", "Local"),
            ("exposure", "empty", "Empty"),
            ("exposure", "other", "Other"),
            ("future", "local", "Future"),
        ])
        db.executemany("INSERT INTO collection_zone VALUES (?, ?, ?, ?, ?)", [
            ("exposure", "local", 1, "a", gorge),
            ("exposure", "local", 2, "b", ridge),
            ("exposure", "other", 1, "c", ridge),
            ("future", "local", 1, "d", gorge),
        ])
    gazetteer = tmp_path / "ES.txt"
    gazetteer.write_text(
        "1\tTown\tTown\t\t42\t1\tP\tPPL\n"
        "2\tNamed Gorge\tNamed Gorge\t\t42\t1.01\tT\tGRGE\n"
        "3\tNamed Ridge\tNamed Ridge\t\t42\t1.11\tT\tRDGE\n"
    )
    photo = Photo(
        "https://example.org/ridge.jpg", "source", "creator", "CC BY", "license",
    )
    legacy = tmp_path / "ranking-enrichment.sqlite3"
    with sqlite3.connect(legacy) as db:
        db.execute(
            "CREATE TABLE place_photo (place_id, checked_at, image_url, image_source, "
            "image_creator, image_license, image_license_url)"
        )
        db.execute("INSERT INTO place_photo VALUES (3, 0, ?, ?, ?, ?, ?)", (
            photo.image_url, photo.image_source, photo.image_creator,
            photo.image_license, photo.image_license_url,
        ))
    calls: list[int] = []
    matches: list[tuple[float, float]] = []
    match = Gazetteer.match

    def track_match(gazetteer: Gazetteer, lat: float, lon: float) -> tuple[Place, int]:
        matches.append((lat, lon))
        return match(gazetteer, lat, lon)


    def find_photo(_session: requests.Session, place: Place) -> None:
        calls.append(place.id)
        return None

    monkeypatch.setattr(Gazetteer, "match", track_match)
    monkeypatch.setattr("highliner.etls.collections.enrichment.find_photo", find_photo)
    monkeypatch.setattr(
        "highliner.etls.collections.enrichment.time.sleep", lambda _: None,
    )
    output = enrich_collections(tmp_path, gazetteer, 2)
    assert output == snapshot
    assert not (tmp_path / "collections-enrichment.sqlite3").exists()
    assert enrich_collections(tmp_path, gazetteer, 2) == output
    with sqlite3.connect(output) as db:
        assert db.execute(
            "SELECT zone_id, name FROM zone_place ORDER BY zone_id"
        ).fetchall() == [
            ("a", "Named Gorge"), ("b", "Named Ridge"), ("c", "Named Ridge"),
        ]
        assert db.execute(
            "SELECT region, snapshot_id, image_url, image_creator, image_license "
            "FROM collection_cover ORDER BY region"
        ).fetchall() == [
            ("empty", "test-snapshot", None, None, None),
            ("local", "test-snapshot", photo.image_url, "creator", "CC BY"),
            ("other", "test-snapshot", photo.image_url, "creator", "CC BY"),
        ]
    assert calls == [2]
    assert sorted(matches) == [(42.0, 1.01), (42.0, 1.11), (42.0, 1.11)]
    enrich_collections(tmp_path, gazetteer, 0)
    with sqlite3.connect(output) as db:
        assert db.execute(
            "SELECT image_url FROM collection_cover ORDER BY region"
        ).fetchall() == [(None,), (None,), (None,)]
    assert calls == [2]

    _assert_incremental(snapshot, gazetteer, output, matches, calls)


def _assert_incremental(
    snapshot: Path, gazetteer: Path, output: Path,
    matches: list[tuple[float, float]], calls: list[int],
) -> None:
    matches.clear()
    with sqlite3.connect(snapshot) as db:
        db.execute("UPDATE snapshot SET snapshot_id = 'next-snapshot'")
        db.execute("UPDATE collection_zone SET zone_id = 'e' WHERE zone_id = 'b'")
    enrich_collections(snapshot.parent, gazetteer, 2)
    assert matches == [(42.0, 1.11)]
    assert calls == [2]
    with sqlite3.connect(output) as db:
        rows = db.execute("SELECT zone_id FROM zone_place ORDER BY zone_id").fetchall()
        assert rows == [("a",), ("c",), ("e",)]
    matches.clear()
    gazetteer.write_text(gazetteer.read_text().replace("Named Ridge", "New Ridge"))
    enrich_collections(snapshot.parent, gazetteer, 2)
    with sqlite3.connect(output) as db:
        name = db.execute("SELECT name FROM zone_place WHERE zone_id = 'e'").fetchone()
        assert name == ("New Ridge",)
    assert len(matches) == 3
    assert calls == [2]


@pytest.mark.parametrize("region", ["local", "catalonia"])
def test_river_enrichment_uses_a_credited_gorge_cover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, region: str,
) -> None:
    country = tmp_path / "spain"
    country.mkdir()
    snapshot = country / "collections.sqlite3"
    with sqlite3.connect(snapshot) as db:
        db.executescript(_SCHEMA)
        db.execute("INSERT INTO snapshot VALUES ('test-snapshot')")
        db.execute(
            "INSERT INTO collection VALUES "
            "('rivers', ?, 'Local', 1, 42, NULL, '{}')", (region,),
        )
        db.execute(
            "INSERT INTO collection VALUES "
            "('rivers', 'no-photo', 'No Photo', 1, 42, NULL, '{}')"
        )
        db.execute(
            "INSERT INTO collection_zone VALUES ('rivers', 'no-photo', 1, 'river', ?)",
            ('{"properties":{"center":[1,42],"river_name":"RIO EBRO"}}',),
        )
        db.executemany(
            "INSERT INTO collection_zone VALUES ('rivers', ?, ?, ?, ?)", [
                (region, 1, "town", '{"properties":{"center":[1,42]}}'),
                (region, 2, "gorge", '{"properties":{"center":[1.1,42]}}'),
            ],
        )
    gazetteer = tmp_path / "ES.txt"
    gazetteer.write_text(
        "1\tTown\tTown\t\t42\t1\tP\tPPL\n"
        "2\tNamed Gorge\tNamed Gorge\t\t42\t1.1\tT\tGRGE\n"
    )
    photo = Photo("gorge.jpg", "source", "creator", "CC BY", "license")
    calls = []

    def find_photo(_session: requests.Session, place: Place) -> Photo:
        calls.append(place.name)
        return photo

    monkeypatch.setattr("highliner.etls.collections.enrichment.find_photo", find_photo)
    monkeypatch.setattr(
        "highliner.etls.collections.enrichment.time.sleep", lambda _: None,
    )
    river_calls = []

    def find_river_photo(
        _session: requests.Session, name: str, latitude: float, longitude: float,
    ) -> Photo:
        river_calls.append((name, latitude, longitude))
        return Photo("ebro.jpg", "river source", "river creator", "CC BY", "license")

    monkeypatch.setattr(
        "highliner.etls.collections.river_covers.find_river_photo", find_river_photo,
    )
    enrich_collections(country, gazetteer, 2)
    enrich_collections(country, gazetteer, 2)
    assert calls == ["Named Gorge"]
    assert river_calls == [("EBRO", 42, 1)]
    with sqlite3.connect(snapshot) as db:
        names = db.execute(
            "SELECT name FROM zone_place WHERE zone_id != 'river' ORDER BY zone_id"
        ).fetchall()
        assert names == [("Named Gorge",), ("Town",)]
        cover = db.execute(
            "SELECT image_url, image_creator, image_license FROM collection_cover "
            "WHERE region = ?", (region,),
        ).fetchone()
        assert cover == ("gorge.jpg", "creator", "CC BY")
        assert db.execute(
            "SELECT image_url, image_creator, image_license FROM collection_cover "
            "WHERE region = 'no-photo'"
        ).fetchone() == ("ebro.jpg", "river creator", "CC BY")


def test_commons_photo_requires_a_matching_name_and_reuse_credit() -> None:
    from highliner.etls.services.commons_photos import _photo

    metadata = {
        "Artist": {"value": "<a href='/wiki/User:Example'>Photographer</a>"},
        "LicenseShortName": {"value": "CC BY 4.0"},
        "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"},
    }
    page = {
        "title": "File:View of Named Gorge.jpg",
        "imageinfo": [{
            "mime": "image/jpeg",
            "thumburl": "https://thumb.wikimedia.org/example.jpg?utm_source=commons",
            "descriptionurl": "https://commons.wikimedia.org/wiki/File:Example.jpg",
            "extmetadata": metadata,
        }],
    }
    photo = _photo(page, "Named Gorge")
    assert photo is not None
    assert photo.image_creator == "Photographer"
    assert photo.image_url == "https://thumb.wikimedia.org/example.jpg"
    assert _photo(page, "Other Gorge") is None
    metadata["LicenseShortName"]["value"] = "Unverified"
    assert _photo(page, "Named Gorge") is None
