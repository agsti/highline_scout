"""Metadata and ordered zone membership shared by collection builders."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class CollectionZone:
    zone_id: str
    feature: dict[str, Any]


@dataclass(frozen=True)
class Collection:
    name: str
    center_lon: float
    center_lat: float
    zones: tuple[CollectionZone, ...]
    image_url: str | None = None
    names: dict[str, str] = field(default_factory=dict)
