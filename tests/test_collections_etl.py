import json
import sqlite3
from pathlib import Path

import pytest

from highliner.etls.chunk.candidates import save_candidates
from highliner.etls.collections.enrichment import SCHEMA
from highliner.etls.collections.snapshot import rebuild_collections
from highliner.models.anchor import Anchor
from highliner.models.candidate import Candidate


def test_rebuild_creates_one_exposure_collection_per_region(tmp_path: Path) -> None:
    country = tmp_path / "spain"
    for region, starts in {
        "east": [(400_000, 100, 100), (400_500, 100, 90), (402_000, 300, 75)],
        "west": [(400_020, 100, 99), (404_000, 301, 500), (406_000, 70, 300)],
        "empty": [],
    }.items():
        folder = country / region
        (folder / "pairs").mkdir(parents=True)
        (folder / "grid.json").write_text(json.dumps({
            "bbox": [390000, 4600000, 420000, 4630000],
            "chunk_m": 10000, "crs": "EPSG:25831",
        }))
        pairs = [
            Candidate(Anchor(x, 4610000, 500, ()), Anchor(x + length, 4610000, 500, ()),
                      length, exposure, 0)
            for x, length, exposure in starts
        ]
        if pairs:
            save_candidates(pairs, folder / "pairs" / "q_0_0.parquet")

    snapshot = rebuild_collections(country)
    query = "SELECT region, position, zone_id, zone FROM collection_zone ORDER BY 1, 2"
    with sqlite3.connect(snapshot) as db:
        snapshot_id = db.execute("SELECT snapshot_id FROM snapshot").fetchone()
        rows = db.execute(query).fetchall()
        collections = db.execute(
            "SELECT kind, region, name, center_lon, center_lat, image_url "
            "FROM collection ORDER BY region"
        ).fetchall()
    assert [(kind, region, name) for kind, region, name, *_ in collections] == [
        ("exposure", "east", "east"),
        ("exposure", "empty", "empty"),
        ("exposure", "west", "west"),
    ]
    assert [(region, pos, json.loads(zone)["properties"]["height_max"])
            for region, pos, _, zone in rows] == [
        ("east", 1, 100), ("east", 2, 75), ("west", 1, 99),
    ]
    assert list(collections[0][3:5]) == json.loads(rows[0][3])["properties"]["center"]
    assert -180 < collections[1][3] < 180
    assert -90 < collections[1][4] < 90
    assert all(row[5] is None for row in collections)

    rebuild_collections(country)
    with sqlite3.connect(snapshot) as db:
        assert db.execute(query).fetchall() == rows
        assert db.execute("SELECT snapshot_id FROM snapshot").fetchone() == snapshot_id

    original = snapshot.read_bytes()
    (country / "west" / "grid.json").write_text("invalid")
    with pytest.raises(json.JSONDecodeError):
        rebuild_collections(country)
    assert snapshot.read_bytes() == original


def test_rebuild_imports_and_preserves_legacy_enrichment(tmp_path: Path) -> None:
    region = tmp_path / "empty"
    region.mkdir()
    grid = region / "grid.json"
    grid.write_text(json.dumps({
        "bbox": [390000, 4600000, 420000, 4630000],
        "chunk_m": 10000, "crs": "EPSG:25831",
    }))
    snapshot = rebuild_collections(tmp_path)
    with sqlite3.connect(snapshot) as db:
        snapshot_id, = db.execute("SELECT snapshot_id FROM snapshot").fetchone()
    legacy = tmp_path / "collections-enrichment.sqlite3"
    with sqlite3.connect(legacy) as db:
        db.executescript(SCHEMA)
        db.execute("INSERT INTO enriched_snapshot VALUES (?)", (snapshot_id,))
        db.execute(
            "INSERT INTO collection_cover VALUES "
            "('exposure', 'empty', ?, 'photo', 'source', 'creator', 'license', 'link')",
            (snapshot_id,),
        )
        db.execute(
            "INSERT INTO place_photo VALUES (1, 0, 'photo', 'source', 'creator', "
            "'license', 'link')"
        )
    rebuild_collections(tmp_path)
    with sqlite3.connect(snapshot) as db:
        assert db.execute("SELECT snapshot_id FROM enriched_snapshot").fetchone() == (
            snapshot_id,
        )
        cover = db.execute("SELECT image_url FROM collection_cover").fetchone()
        assert cover == ("photo",)

    # A changed build publishes new collection rows while retaining cached photos.
    grid.write_text(json.dumps({
        "bbox": [391000, 4600000, 420000, 4630000],
        "chunk_m": 10000, "crs": "EPSG:25831",
    }))
    rebuild_collections(tmp_path)
    with sqlite3.connect(snapshot) as db:
        new_id, = db.execute("SELECT snapshot_id FROM snapshot").fetchone()
        assert new_id != snapshot_id
        photos = db.execute("SELECT image_url FROM place_photo").fetchall()
        assert photos == [("photo",)]
        assert db.execute("SELECT snapshot_id FROM enriched_snapshot").fetchone() == (
            snapshot_id,
        )
        assert db.execute("SELECT filename FROM enrichment_import").fetchall() == [
            (legacy.name,),
        ]
