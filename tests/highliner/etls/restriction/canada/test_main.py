from pathlib import Path
from zipfile import ZipFile

import geopandas as gpd
from shapely.geometry import MultiPolygon, box

from highliner.etls.restriction.canada import main as canada


def test_main_builds_overlay_from_cached_cpcad_archive(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    restrictions = data_dir / "canada" / "restrictions"
    raw = restrictions / "raw"
    raw.mkdir(parents=True)
    geodatabase = tmp_path / "sites.gdb"
    gpd.GeoDataFrame(
        {"NAME_E": ["Example Park"]},
        geometry=[MultiPolygon([
            box(-82.0, 43.0, -81.9, 43.1),
            box(-82.0, 43.2, -81.9, 43.3),
        ])],
        crs="EPSG:4326",
    ).to_crs("EPSG:3978").to_file(
        geodatabase, driver="OpenFileGDB", layer="ProtectedConservedArea_2025",
    )
    with ZipFile(raw / "ProtectedConservedArea_2025.zip", "w") as archive:
        for member in geodatabase.iterdir():
            archive.write(member, member.relative_to(tmp_path))

    canada.main(["--data-dir", str(data_dir)])

    overlay = gpd.read_parquet(restrictions / "ca_protected.parquet")
    assert overlay.crs.to_epsg() == 4326
    assert overlay["name"].tolist() == ["Example Park", "Example Park"]
    assert overlay.geom_type.tolist() == ["Polygon", "Polygon"]
    assert overlay.geometry.is_valid.all()
