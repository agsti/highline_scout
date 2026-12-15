"""Tests for the United Kingdom's JNCC restriction source adapter."""
from pathlib import Path
from zipfile import ZipFile

import geopandas as gpd
from shapely.geometry import box

from highliner.etls.restriction.united_kingdom import main as uk


def test_main_builds_both_designations_for_great_britain_and_northern_ireland(
        tmp_path: Path) -> None:
    restrictions = tmp_path / "united_kingdom" / "restrictions"
    raw = restrictions / "raw"
    raw.mkdir(parents=True)
    for kind, sources in uk._SOURCES.items():
        for place, crs, lon, source in zip(
                ("GB", "NI"), ("EPSG:27700", "EPSG:29902"), (-3.0, -6.0),
                sources, strict=True):
            scratch = tmp_path / f"{kind}-{place}"
            scratch.mkdir()
            frame = gpd.GeoDataFrame(
                {"SITENAME": [f"{place} {kind}"]},
                geometry=[box(lon, 54.0, lon + 0.1, 54.1)],
                crs="EPSG:4326",
            )
            frame.to_crs(crs).to_file(scratch / "sites.shp")
            with ZipFile(raw / Path(source).name, "w") as archive:
                for component in scratch.iterdir():
                    archive.write(component, component.name)

    uk.main(["--data-dir", str(tmp_path)])

    for kind in ("sac", "spa"):
        frame = gpd.read_parquet(restrictions / f"uk_{kind}.parquet")
        assert frame.name.tolist() == [f"GB {kind}", f"NI {kind}"]
        assert frame.crs.to_epsg() == 4326
        assert frame.is_valid.all()
        assert frame.total_bounds[0] < -5.9
        assert frame.total_bounds[2] > -3.1
