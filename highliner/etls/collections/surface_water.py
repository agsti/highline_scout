"""Match mapped reaches to historically persistent surface water."""

import math
import shutil
from contextlib import ExitStack
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import rasterio
import requests
from affine import Affine
from numpy.typing import NDArray
from pyproj import Transformer
from rasterio.merge import merge
from rasterio.warp import transform_bounds
from requests.adapters import HTTPAdapter
from shapely import distance, points
from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry
from urllib3.util.retry import Retry

from highliner.server.repositories.chunked_store import Grid

SURFACE_WATER_SOURCE = "https://global-surface-water.appspot.com/download"
WATER_SEARCH_M = 250
MAX_PIXEL_RIVER_DISTANCE_M = 50
SEARCH_RADIUS_CELLS = 15
MIN_OCCURRENCE = 60
MIN_WATER_MONTHS = 8
MAX_MOSAIC_DEGREES2 = 16
_TILE_ROOT = "https://storage.googleapis.com/water-world/download2024/VER1-5"


@dataclass(frozen=True)
class WaterPixel:
    point: Point
    occurrence: int
    months: int


@dataclass(frozen=True)
class SurfaceWater:
    occurrence: NDArray[np.uint8]
    seasonality: NDArray[np.uint8]
    transform: Affine
    to_wgs84: Transformer
    from_wgs84: Transformer

    def near(self, point: Point, reach: BaseGeometry) -> WaterPixel | None:
        lon, lat = self.to_wgs84.transform(point.x, point.y)
        col, row = (~self.transform) * (lon, lat)
        # Fifteen Landsat cells cover the search radius at Spain's latitudes.
        left = max(0, math.floor(col) - SEARCH_RADIUS_CELLS)
        top = max(0, math.floor(row) - SEARCH_RADIUS_CELLS)
        right = math.floor(col) + SEARCH_RADIUS_CELLS + 1
        bottom = math.floor(row) + SEARCH_RADIUS_CELLS + 1
        if right <= 0 or bottom <= 0:
            return None
        occurrence = self.occurrence[top:bottom, left:right]
        months = self.seasonality[top:bottom, left:right]
        rows, cols = np.nonzero(
            (occurrence >= MIN_OCCURRENCE) & (occurrence <= 100)
            & (months >= MIN_WATER_MONTHS) & (months <= 12)
        )
        if not rows.size:
            return None
        lons, lats = self.transform * (cols + left + 0.5, rows + top + 0.5)
        xs, ys = self.from_wgs84.transform(lons, lats)
        distances = np.hypot(xs - point.x, ys - point.y)
        nearby = np.flatnonzero(distances <= WATER_SEARCH_M)
        on_reach = distance(points(xs[nearby], ys[nearby]), reach)
        eligible = nearby[on_reach <= MAX_PIXEL_RIVER_DISTANCE_M]
        if not eligible.size:
            return None
        i = int(eligible[distances[eligible].argmin()])
        return WaterPixel(
            Point(float(xs[i]), float(ys[i])),
            int(occurrence[rows[i], cols[i]]), int(months[rows[i], cols[i]]),
        )


def _tile_names(bounds: tuple[float, float, float, float]) -> list[str]:
    west, south, east, north = bounds
    west_edges = range(math.floor(west / 10) * 10, math.ceil(east / 10) * 10, 10)
    north_edges = range(
        math.floor(south / 10) * 10 + 10, math.ceil(north / 10) * 10 + 1, 10,
    )
    return [
        f"{abs(x)}{'W' if x < 0 else 'E'}_{abs(y)}{'S' if y < 0 else 'N'}"
        for x in west_edges for y in north_edges
    ]


def _water_tile(directory: Path, product: str, tile: str) -> Path:
    name = f"{product}_{tile}_v1_5_2024.tif"
    path = directory / name
    if not path.is_file():
        with TemporaryDirectory(dir=directory) as temporary:
            pending = Path(temporary) / name
            with requests.Session() as session:
                session.mount("https://", HTTPAdapter(max_retries=Retry(
                    total=4, backoff_factor=2,
                    status_forcelist=(429, 500, 502, 503, 504),
                )))
                url = f"{_TILE_ROOT}/{product}/{name}"
                with session.get(url, stream=True, timeout=(15, 60)) as response:
                    response.raise_for_status()
                    with pending.open("wb") as file:
                        shutil.copyfileobj(response.raw, file)
            pending.replace(path)
    return path


def _surface_window(
    directory: Path, bounds: tuple[float, float, float, float], crs: str,
    *, align: bool = True,
) -> SurfaceWater:
    mosaics = []
    tiles = _tile_names(bounds)
    with ExitStack() as stack:
        for product in ("occurrence", "seasonality"):
            datasets = [
                stack.enter_context(rasterio.open(path))
                for path in (_water_tile(directory, product, tile) for tile in tiles)
            ]
            mosaics.append(merge(
                datasets, bounds=bounds, indexes=[1], nodata=255,
                target_aligned_pixels=align,
            ))
    (occurrence, affine), (seasonality, seasonality_affine) = mosaics
    if affine != seasonality_affine or occurrence.shape != seasonality.shape:
        raise ValueError("Surface-water rasters are not aligned")
    return SurfaceWater(
        occurrence[0], seasonality[0], affine,
        Transformer.from_crs(crs, "EPSG:4326", always_xy=True),
        Transformer.from_crs("EPSG:4326", crs, always_xy=True),
    )


@dataclass(frozen=True)
class WindowedSurfaceWater:
    directory: Path
    crs: str
    to_wgs84: Transformer

    def near(self, point: Point, reach: BaseGeometry) -> WaterPixel | None:
        lon, lat = self.to_wgs84.transform(point.x, point.y)
        if not -60 <= lat < 80:
            return None
        return _water_block(
            self.directory, self.crs, math.floor(lon * 10), math.floor(lat * 10),
        ).near(point, reach)


@lru_cache(maxsize=32)
def _water_block(directory: Path, crs: str, x: int, y: int) -> SurfaceWater:
    # Each 0.1-degree window has at least 0.05 degrees of overlap on land,
    # enough for the 250 m search radius throughout the product latitude range.
    bounds = (
        max(-180, x / 10 - 0.05), max(-60, y / 10 - 0.05),
        min(180, (x + 1) / 10 + 0.05), min(80, (y + 1) / 10 + 0.05),
    )
    return _surface_window(directory, bounds, crs)


def load_surface_water(
    directory: Path, grid: Grid,
) -> SurfaceWater | WindowedSurfaceWater:
    directory.mkdir(exist_ok=True)
    west, south, east, north = grid.bbox
    margin = WATER_SEARCH_M + 150
    bounds = transform_bounds(
        grid.crs, "EPSG:4326",
        west - margin, south - margin, east + margin, north + margin,
    )
    width = (bounds[2] - bounds[0]) % 360
    height = bounds[3] - bounds[1]
    if (width * height > MAX_MOSAIC_DEGREES2 or bounds[0] > bounds[2]
            or bounds[1] < -60 or bounds[3] > 80):
        return WindowedSurfaceWater(
            directory, grid.crs, Transformer.from_crs(
                grid.crs, "EPSG:4326", always_xy=True,
            ),
        )
    return _surface_window(directory, bounds, grid.crs, align=False)
