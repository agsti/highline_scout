from pathlib import Path
from zipfile import ZipFile

import geopandas as gpd
from shapely.geometry import box

from highliner.etls.restriction.ireland import main as ireland


def test_main_reads_all_shapefiles_and_preserves_each_source_crs(
    tmp_path: Path,
) -> None:
    raw_dir = tmp_path / "ireland" / "restrictions" / "raw"
    raw_dir.mkdir(parents=True)
    site = gpd.GeoDataFrame(
        {"SITE_NAME": ["Coastal site"]},
        geometry=[box(-10.2, 52.3, -10.1, 52.4)],
        crs="EPSG:4326",
    )
    site.to_crs("EPSG:2157").to_file(tmp_path / "coast.shp")
    site.assign(SITE_NAME="Offshore site").to_file(tmp_path / "offshore.shp")
    for source, filename in ireland._ARCHIVES.items():
        with ZipFile(raw_dir / filename, "w") as archive:
            for path in tmp_path.glob("coast.*"):
                archive.write(path, path.name)
            if source == "sac":
                for path in tmp_path.glob("offshore.*"):
                    archive.write(path, path.name)

    ireland.main(["--data-dir", str(tmp_path)])

    for layer_id, names in {
        "zec": ["Coastal site", "Offshore site"],
        "zepa": ["Coastal site"],
        "enp": ["Coastal site"],
    }.items():
        layer = gpd.read_parquet(raw_dir.parent / f"{layer_id}.parquet")
        assert layer.crs.to_epsg() == 4326
        assert layer["name"].tolist() == names
        for geometry in layer.geometry:
            assert geometry.hausdorff_distance(site.geometry.iloc[0]) < 1e-8
