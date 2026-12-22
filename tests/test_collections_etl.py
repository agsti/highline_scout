import json
import sqlite3
from pathlib import Path
from zipfile import ZipFile

import geopandas as gpd
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pyproj import Transformer
from rasterio.transform import from_origin
from shapely import STRtree
from shapely.geometry import LineString, MultiLineString, Point, box, shape

from highliner.core.geo import reproject_xy
from highliner.etls.chunk.candidates import save_candidates
from highliner.etls.collections import exposure, rivers
from highliner.etls.collections.enrichment import SCHEMA
from highliner.etls.collections.snapshot import rebuild_collections
from highliner.etls.collections.surface_water import SurfaceWater
from highliner.etls.collections.terrain import RegionTerrain
from highliner.models.anchor import Anchor
from highliner.models.candidate import Candidate
from highliner.server.app import create_app


def test_exposure_etl_keeps_backfill_for_each_exclusion_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(exposure, "EXPOSURE_ZONE_LIMIT", 1)
    region = tmp_path / "spain" / "test"
    (region / "pairs").mkdir(parents=True)
    (region / "grid.json").write_text(json.dumps({
        "bbox": [390000, 4600000, 420000, 4630000],
        "chunk_m": 10000, "crs": "EPSG:25831",
    }))
    save_candidates([
        Candidate(Anchor(x, 4610000, 500, ()), Anchor(x + 100, 4610000, 500, ()),
                  100, height, 0)
        for x, height in zip(range(400000, 410000, 2000), range(100, 50, -10),
                             strict=True)
    ], region / "pairs" / "q_0_0.parquet")
    restrictions = region.parent / "restrictions"
    restrictions.mkdir()
    for layer_id, xs in {"enp": [400000, 404000], "zec": [400000, 402000]}.items():
        layer = gpd.GeoDataFrame(
            geometry=[box(x, 4609900, x + 10, 4610100) for x in xs], crs="EPSG:25831",
        )
        layer.to_crs("EPSG:4326").to_parquet(restrictions / f"{layer_id}.parquet")

    collection = exposure.build_exposure(RegionTerrain(region))

    assert [zone.feature["properties"]["height_max"] for zone in collection.zones] == [
        100, 90, 80, 70,
    ]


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

    restrictions = country / "restrictions"
    restrictions.mkdir()
    crossing = box(400_000, 4_609_900, 400_010, 4_610_100)
    layer = gpd.GeoDataFrame(geometry=[crossing, crossing], crs="EPSG:25831")
    layer.to_crs("EPSG:4326").to_parquet(restrictions / "enp.parquet")

    snapshot = rebuild_collections(country)
    query = "SELECT region, position, zone_id, zone FROM collection_zone ORDER BY 1, 2"
    with sqlite3.connect(snapshot) as db:
        snapshot_id = db.execute("SELECT snapshot_id FROM snapshot").fetchone()
        rows = db.execute(query).fetchall()
        names, = db.execute(
            "SELECT names FROM collection WHERE region = 'east'"
        ).fetchone()
        collections = db.execute(
            "SELECT kind, region, name, center_lon, center_lat, image_url "
            "FROM collection ORDER BY region"
        ).fetchall()
    assert json.loads(names) == {
        "ca": "Els spots més exposats d’East",
        "es": "Los spots más expuestos de East",
        "en": "The most exposed spots in East",
    }
    assert [(kind, region, name) for kind, region, name, *_ in collections] == [
        ("exposure", "east", "east"),
        ("exposure", "empty", "empty"),
        ("exposure", "west", "west"),
    ]
    assert [(region, pos, json.loads(zone)["properties"]["height_max"])
            for region, pos, _, zone in rows] == [
        ("east", 1, 100), ("east", 2, 75), ("west", 1, 99),
    ]
    first, second = [json.loads(row[3])["properties"] for row in rows[:2]]
    assert first["restriction_layers"] == ["enp"]
    assert second["restriction_layers"] == []
    assert list(collections[0][3:5]) == json.loads(rows[0][3])["properties"]["center"]
    assert -180 < collections[1][3] < 180
    assert -90 < collections[1][4] < 90
    assert all(row[5] is None for row in collections)

    rebuild_collections(country)
    with sqlite3.connect(snapshot) as db:
        assert db.execute(query).fetchall() == rows
        assert db.execute("SELECT snapshot_id FROM snapshot").fetchone() == snapshot_id

    _check_collection_map(snapshot, rows[0][2], first["center"])

    original = snapshot.read_bytes()
    (country / "west" / "grid.json").write_text("invalid")
    with pytest.raises(json.JSONDecodeError):
        rebuild_collections(country)
    assert snapshot.read_bytes() == original


def _check_collection_map(snapshot: Path, first_id: str, center: list[float]) -> None:
    country = snapshot.parent
    with TestClient(create_app(country.parent)) as client:
        path = "/collections/exposure/east"
        points = client.get(f"{path}/map").json()
        assert points["type"] == "FeatureCollection"
        assert points["features"][0] == {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": center},
            "properties": {
                "id": first_id, "position": 1, "restriction_layers": ["enp"],
            },
        }
        later = points["features"][1]["properties"]["id"]
        assert client.get(path, params={"limit": 1}).json()["zones"][0]["id"] != later
        assert client.get(f"{path}/{later}").json()["position"] == 2

        # A database published before this map index existed still serves points.
        with sqlite3.connect(snapshot) as db:
            db.execute("DROP TABLE collection_map")
        assert client.get(f"{path}/map").json() == points

    rebuild_collections(country)
    with sqlite3.connect(snapshot) as db:
        assert db.execute("SELECT COUNT(*) FROM collection_map").fetchone() == (3,)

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


def _seed_exposure_snapshot(
    country: Path,
) -> tuple[Path, str, list[tuple[str, str, int, str, str]]]:
    snapshot = rebuild_collections(country, only="exposure")
    with sqlite3.connect(snapshot) as db:
        initial_id, = db.execute("SELECT snapshot_id FROM snapshot").fetchone()
        exposure_rows = db.execute("SELECT * FROM collection_zone").fetchall()
        db.execute("INSERT INTO enriched_snapshot VALUES (?)", (initial_id,))
        db.execute(
            "INSERT INTO collection_cover VALUES "
            "('exposure', 'catalonia', ?, 'photo', 'source', 'creator', "
            "'license', 'link')",
            (initial_id,),
        )
    return snapshot, initial_id, exposure_rows


def _assert_matched_rivers(rows: list[tuple[str, str]]) -> None:
    properties = [json.loads(zone)["properties"] for _, zone in rows]
    assert [item["height_max"] for item in properties] == [70, 90, 150]
    assert [item["river_distance_m"] for item in properties] == [0, 100, 40]
    assert [item["restriction_layers"] for item in properties] == [["enp"], [], []]
    assert [(item["intersects_river"], item["river_name"]) for item in properties] == [
        (True, "Riu Segre"), (False, None), (False, "Wet river"),
    ]
    assert properties[2]["water_occurrence"] == 95
    assert properties[2]["water_months_2024"] == 12
    assert properties[2]["water_span_exposure_m"] == 150
    assert "bathing_distance_m" not in properties[2]
    overlays = [item["related_features"] for item in properties]
    assert all(overlay["type"] == "FeatureCollection" for overlay in overlays)
    named, continuation, bathing = overlays[0]["features"]
    assert bathing["geometry"]["type"] == "Point"
    assert bathing["properties"]["name"] == "Segre bathing site"
    assert properties[0]["bathing_distance_m"] == pytest.approx(50)
    assert [feature["properties"]["kind"] for feature in overlays[1]["features"]] == [
        "bathing_site",
    ]
    assert [feature["properties"]["kind"] for feature in overlays[2]["features"]] == [
        "surface_water",
    ]
    assert named["type"] == "Feature"
    assert named["properties"]["kind"] == "river"
    assert named["properties"]["name"] == "Riu Segre"
    assert continuation["properties"]["name"] == "Riu Segre"
    assert named["geometry"]["type"] == "LineString"
    expected = [
        reproject_xy(x, y, src_crs="EPSG:25831", dst_crs="EPSG:4326")
        for x, y in ((400_050, 4_609_975), (400_050, 4_610_010))
    ]
    assert list(shape(named["geometry"]).coords) == pytest.approx(expected)
    assert all(0 < lon < 4 and 40 < lat < 43
               for lon, lat in named["geometry"]["coordinates"])


def _stub_surface_water(monkeypatch: pytest.MonkeyPatch, y: float) -> None:
    identity = Transformer.from_crs("EPSG:25831", "EPSG:25831", always_xy=True)
    occurrence = np.zeros((1, 81), dtype=np.uint8)
    seasonality = np.zeros_like(occurrence)
    occurrence[0, [0, 80]] = 95
    seasonality[0, [0, 80]] = [12, 3]
    water = SurfaceWater(
        occurrence, seasonality, from_origin(403_987.5, y + 52.5, 25, 25),
        identity, identity,
    )
    monkeypatch.setattr(rivers, "load_surface_water", lambda _directory, _grid: water)


def test_spain_river_collections_use_bathing_and_surface_water_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    country = tmp_path / "spain"
    region = country / "catalonia"
    (region / "pairs").mkdir(parents=True)
    y = 4_610_000
    _stub_surface_water(monkeypatch, y)
    (region / "grid.json").write_text(json.dumps({
        "bbox": [390000, 4600000, 420000, 4630000],
        "chunk_m": 10000, "crs": "EPSG:25831",
    }))
    pairs = [
        Candidate(Anchor(x, y, 500, ()), Anchor(x + 100, y, 500, ()), 100, height, 0)
        for x, height in (
            (400_000, 70), (402_000, 90), (402_170, 99), (404_000, 150), (406_000, 150),
        )
    ]
    save_candidates(pairs, region / "pairs" / "q_0_0.parquet")

    with pytest.raises(ValueError, match="No existing collections database"):
        rebuild_collections(country, only="exposure", in_place=True)
    snapshot, initial_id, exposure_rows = _seed_exposure_snapshot(country)
    inode = snapshot.stat().st_ino
    with pytest.raises(ValueError, match="No rivers collections built"):
        rebuild_collections(country, only="rivers", in_place=True)

    lines = [
        LineString([(400_050, y - 400), (400_050, y + 10)]),
        LineString([(402_000, y + 100), (402_270, y + 100)]),
        LineString([(404_000, y + 40), (404_100, y + 40)]),
        LineString([(400_050, y + 10), (400_050, y + 400)]),
        LineString([(406_000, y + 40), (406_100, y + 40)]),
    ]
    gpd.GeoDataFrame(
        {"Nom_Rio": [
            "  Riu Segre  ", "SIN NOMBRE", "Wet river", "Riu Segre", "Dry river",
        ]},
        geometry=lines, crs="EPSG:25831",
    ).to_file(tmp_path / "rivers.shp")
    source = country / "rivers" / "riospfafs.zip"
    source.parent.mkdir()
    with ZipFile(source, "w") as archive:
        for path in tmp_path.glob("rivers.*"):
            archive.write(path, f"hydrography/{path.name}")

    gpd.GeoDataFrame(
        {
            "bathingWaterIdentifier": ["site-1", "site-2"],
            "bathingWaterName": ["Segre bathing site", "Other bathing site"],
        },
        geometry=[Point(400_050, y), Point(402_000, y + 100)], crs="EPSG:25831",
    ).to_crs("EPSG:4326").to_file(source.parent / "bathing-water-2025.geojson")

    restrictions = country / "restrictions"
    restrictions.mkdir()
    protected = gpd.GeoDataFrame(
        geometry=[box(400_005, y + 5, 400_010, y + 10)], crs="EPSG:25831",
    )
    protected.to_crs("EPSG:4326").to_parquet(restrictions / "enp.parquet")

    rebuild_collections(country, only="rivers", in_place=True)
    rebuild_collections(country, only="rivers", in_place=True)
    with sqlite3.connect(snapshot) as db:
        rows = db.execute(
            "SELECT zone_id, zone FROM collection_zone WHERE kind = 'rivers' "
            "ORDER BY position"
        ).fetchall()
        counts = db.execute(
            "SELECT kind, COUNT(*) FROM collection_zone GROUP BY kind ORDER BY kind"
        ).fetchall()

        final_id, = db.execute("SELECT snapshot_id FROM snapshot").fetchone()
        assert final_id != initial_id
        assert db.execute(
            "SELECT * FROM collection_zone WHERE kind = 'exposure'"
        ).fetchall() == exposure_rows

    assert snapshot.stat().st_ino == inode
    assert counts == [("exposure", 4), ("rivers", 3)]
    _assert_matched_rivers(rows)

    with TestClient(create_app(tmp_path)) as client:
        exposure = client.get("/collections/exposure/catalonia")
        assert exposure.json()["image"]["image_url"] == "photo"
        collection_url = "/collections/rivers/catalonia"
        response = client.get(collection_url)
        assert response.status_code == 200
        zones = response.json()["zones"]
        assert [item["position"] for item in zones] == [1, 2, 3]

        response = client.get(
            collection_url, params={"exclude_in_restriction": "enp", "limit": 1},
        )
        assert response.status_code == 200
        filtered = response.json()
        assert [item["position"] for item in filtered["zones"]] == [
            next(item["position"] for item in zones
                 if not item["zone"]["properties"]["restriction_layers"])
        ]
        assert filtered["next_cursor"].endswith(":2")


def test_non_spanish_river_collection_publishes_water_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    country = tmp_path / "canada"
    region = country / "test_region"
    (region / "pairs").mkdir(parents=True)
    (region / "grid.json").write_text(json.dumps({
        "bbox": [390000, 4600000, 420000, 4630000],
        "chunk_m": 10000, "crs": "EPSG:25831",
    }))
    y = 4_610_000
    _stub_surface_water(monkeypatch, y)
    save_candidates([
        Candidate(
            Anchor(404_000, y, 500, ()), Anchor(404_100, y, 500, ()), 100, 150, 0,
        ),
    ], region / "pairs" / "q_0_0.parquet")

    source = country / "rivers" / "normalized.parquet"
    source.parent.mkdir()
    gpd.GeoDataFrame(
        {"name": ["Wet river"]},
        geometry=[LineString([(404_000, y + 40), (404_100, y + 40)])],
        crs="EPSG:25831",
    ).to_crs("EPSG:4326").to_parquet(source, write_covering_bbox=True)
    adapter = SimpleNamespace(prepare=lambda _: source, RIVER_CREDIT="Test provider")
    monkeypatch.setattr(rivers, "import_module", lambda _: adapter)

    snapshot = rebuild_collections(country)
    with sqlite3.connect(snapshot) as db:
        row = db.execute(
            "SELECT zone FROM collection_zone WHERE kind = 'rivers'",
        ).fetchone()
    properties = json.loads(row[0])["properties"]
    assert properties["river_name"] == "Wet river"
    assert properties["river_source"] == "Test provider"
    assert properties["water_occurrence"] == 95
    assert "bathing_distance_m" not in properties


@pytest.mark.parametrize("offset", [0, 100, 101])
def test_dense_river_matching_preserves_distance_and_name_ties(offset: int) -> None:
    spans = [
        LineString([(x, 0), (x + 80, 0)]) for x in range(160)
    ]
    reach = LineString([(20, offset), (200, offset)])
    index = STRtree([reach, reach, reach])
    names = [None, "Zulu", "Alpha"]
    geometry = MultiLineString(spans)

    compact = rivers._nearest_river(index, names, geometry, [])
    dense = rivers._nearest_river(index, names, geometry, spans)
    assert dense == compact
    if offset <= 100:
        assert dense == rivers.RiverMatch(offset, "Alpha", 2)
    else:
        assert dense is None
