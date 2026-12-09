"""Rank scouting zones from stored Highliner Finder candidate partitions."""

import argparse
import json
from itertools import combinations
from pathlib import Path

import pyarrow as pa
import pyarrow.dataset as ds
from pyproj import CRS, Transformer
from shapely.ops import transform

from highliner.models.anchor import Anchor
from highliner.models.candidate import Candidate
from highliner.server.services.zones import (
    build_zones,
    dedup_candidates,
    reproject_candidates,
)

COLUMNS = "ax ay aelev bx by belev length exposure height_diff".split()
SCHEMA = pa.schema([(name, pa.float64()) for name in COLUMNS])


def read_pairs(region, length_filter):
    files = sorted(region.glob("pairs/q_*.parquet"))
    if not files:
        raise ValueError(f"No candidate partitions in {region}")
    data = ds.dataset(files, schema=SCHEMA, format="parquet")
    anchors = {}
    pairs = []
    for batch in data.to_batches(filter=length_filter):
        for row in zip(*(column.to_pylist() for column in batch.columns), strict=True):
            ax, ay, az, bx, by, bz, length, exposure, difference = row
            keys = [(ax, ay, az), (bx, by, bz)]
            for key in keys:
                if key not in anchors:
                    anchors[key] = Anchor(*key, sectors=())
            pairs.append(Candidate(
                anchors[keys[0]], anchors[keys[1]], length, exposure, difference,
            ))
    return pairs


def select_zones(zones, count, spacing):
    selected = []
    for zone in zones:
        if all(zone.polygon.distance(other.polygon) >= spacing for other in selected):
            selected.append(zone)
        if len(selected) == count:
            break
    return selected


def export_zone(zone, convert):
    polygon = transform(convert, zone.polygon)
    center = polygon.centroid
    return {
        "polygon": list(polygon.exterior.coords),
        "center": [center.y, center.x],
        "peak": zone.height_max,
        "low": zone.height_min,
        "minLength": zone.length_min,
        "maxLength": zone.length_max,
        "pairs": zone.n_pairs,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("regions", nargs="+", type=Path)
    parser.add_argument("--min-length", type=float, required=True)
    parser.add_argument("--max-length", type=float)
    parser.add_argument("--spacing", type=float, default=1000)
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.count < 1 or min(args.min_length, args.spacing) < 0:
        parser.error("Use a positive count and nonnegative minimum length and spacing.")
    length_filter = ds.field("length") > args.min_length
    if args.max_length is not None:
        if args.max_length <= args.min_length:
            parser.error("The maximum length must exceed the minimum.")
        length_filter &= ds.field("length") <= args.max_length

    crs_by_region = {
        region: json.loads((region / "grid.json").read_text())["crs"]
        for region in args.regions
    }
    target = next(iter(crs_by_region.values()))
    crs = CRS.from_user_input(target)
    if not crs.is_projected or crs.axis_info[0].unit_conversion_factor != 1:
        parser.error("The first region must use a projected CRS in metres.")
    pairs = []
    for region, source in crs_by_region.items():
        region_pairs = read_pairs(region, length_filter)
        pairs.extend(reproject_candidates(region_pairs, source, target))
    ranked = build_zones(dedup_candidates(pairs))
    selected = select_zones(ranked, args.count, args.spacing)
    closest = min(
        (a.polygon.distance(b.polygon) for a, b in combinations(selected, 2)),
        default=None,
    )
    convert = Transformer.from_crs(target, 4326, always_xy=True).transform
    args.output.write_text(json.dumps({
        "minLength": args.min_length, "maxLength": args.max_length,
        "spacing": args.spacing, "requestedCount": args.count, "closest": closest,
        "zones": [export_zone(zone, convert) for zone in selected],
    }))


if __name__ == "__main__":
    main()
