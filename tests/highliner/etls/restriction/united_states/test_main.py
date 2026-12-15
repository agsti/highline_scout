"""PAD-US pagination and GeoParquet output."""
from pathlib import Path
from typing import Any

import geopandas as gpd
import pytest
from shapely.geometry import box, mapping

from highliner.etls.restriction.united_states import main


def test_main_builds_all_pages_and_reuses_cached_geojson(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    queries: list[int] = []

    def query(params: dict[str, str | int | float]) -> dict[str, Any]:
        offset = int(params["resultOffset"])
        assert params["where"] == "GAP_Sts IN ('1','2')"
        assert params["orderByFields"] == "OBJECTID"
        queries.append(offset)
        return {
            "type": "FeatureCollection",
            "properties": {"exceededTransferLimit": offset == 0},
            "features": [
                {
                    "type": "Feature",
                    "properties": {"OBJECTID": index, "Unit_Nm": f"Area {index}"},
                    "geometry": mapping(box(-120, 40, -119, 41)),
                }
                for index in range(offset, min(offset + 2, 3))
            ],
        }

    monkeypatch.setattr(main, "_PAGE_SIZE", 2)
    monkeypatch.setattr(main, "_query", query)
    main.main(["--data-dir", str(tmp_path)])
    assert queries == [0, 2]

    layer_path = tmp_path / "united_states" / "restrictions" / "us_protected.parquet"
    layer = gpd.read_parquet(layer_path)
    assert layer["name"].tolist() == ["Area 0", "Area 1", "Area 2"]
    assert layer.crs.to_epsg() == 4326

    main.main(["--data-dir", str(tmp_path)])
    assert queries == [0, 2]
