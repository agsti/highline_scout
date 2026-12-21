"""Compact map features derived from ranked collection membership."""

from collections.abc import Iterable
from typing import Any


def collection_map(
    zones: Iterable[tuple[int, str, dict[str, Any]]],
) -> dict[str, Any]:
    features = []
    for position, zone_id, zone in zones:
        properties = zone.get("properties", {})
        center = properties.get("center")
        if center is None:
            continue
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": center},
            "properties": {
                "id": zone_id,
                "position": position,
                "restriction_layers": properties.get("restriction_layers", []),
            },
        })
    return {"type": "FeatureCollection", "features": features}
