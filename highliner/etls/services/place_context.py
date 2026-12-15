"""Match zone centers to named nearby features in a GeoNames country dump."""

import math
from dataclasses import dataclass
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

from scipy.spatial import cKDTree

_EARTH_M = 6_371_008.8
_TERRAIN_CODES = {
    "CNYN", "CONE", "CRQ", "DLTA", "GRGE", "HLL", "HLLS", "MT", "MTS",
    "PASS", "PK", "PKS", "PLAT", "RDGE", "RK", "RKS", "SLP", "SPUR",
    "VAL", "VALS",
}


@dataclass(frozen=True)
class Place:
    id: int
    name: str
    latitude: float
    longitude: float
    code: str


def _unit(lat: float, lon: float) -> tuple[float, float, float]:
    lat, lon = math.radians(lat), math.radians(lon)
    return math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)


def _places(lines: TextIOWrapper) -> tuple[list[Place], list[Place]]:
    terrain: list[Place] = []
    towns: list[Place] = []
    for line in lines:
        fields = line.rstrip("\n").split("\t")
        if len(fields) < 8 or not fields[1].strip():
            continue
        key, name, _, _, lat, lon, kind, code = fields[:8]
        if (kind == "T" and code in _TERRAIN_CODES) or (
            kind == "P" and code not in {"PPLX", "PPLH", "PPLQ", "PPLW"}
        ):
            place = Place(int(key), name, float(lat), float(lon), code)
            (terrain if kind == "T" else towns).append(place)
    return terrain, towns


class Gazetteer:
    def __init__(self, path: Path) -> None:
        if path.suffix == ".zip":
            with ZipFile(path) as archive:
                entry = next(name for name in archive.namelist()
                             if len(name) == 6 and name.endswith(".txt"))
                with TextIOWrapper(archive.open(entry), encoding="utf-8") as lines:
                    terrain, towns = _places(lines)
        else:
            with path.open(encoding="utf-8") as lines:
                terrain, towns = _places(lines)
        if not terrain and not towns:
            raise ValueError(f"No named terrain or settlements found in {path}")
        self._indexes = [
            (places, cKDTree([_unit(p.latitude, p.longitude) for p in places]))
            for places in (terrain, towns) if places
        ]

    def match(self, lat: float, lon: float) -> tuple[Place, int]:
        point = _unit(lat, lon)
        for places, tree in self._indexes:
            chord, index = tree.query(point)
            distance = round(2 * _EARTH_M * math.asin(min(1, float(chord) / 2)))
            if distance <= 3000:
                return places[index], distance
        return places[index], distance
