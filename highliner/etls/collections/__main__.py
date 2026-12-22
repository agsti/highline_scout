"""Publish regional scouting-zone collections from precomputed terrain pairs."""

import argparse
import logging
from pathlib import Path

from highliner.core import config
from highliner.etls.collections.registry import COLLECTION_KINDS
from highliner.etls.collections.snapshot import rebuild_collections


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("country")
    parser.add_argument("--data-dir", type=Path, default=config.DATA_DIR)
    parser.add_argument(
        "--only", choices=COLLECTION_KINDS,
        help="Build and publish only this collection kind.",
    )
    parser.add_argument(
        "--in-place", action="store_true",
        help="Update the existing database in place and fail if it does not exist.",
    )
    args = parser.parse_args()
    if args.country in {"", ".", ".."} or Path(args.country).name != args.country:
        parser.error("Use a country directory name.")
    logging.basicConfig(level=logging.INFO)
    try:
        snapshot = rebuild_collections(
            args.data_dir / args.country, only=args.only, in_place=args.in_place,
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(snapshot)


if __name__ == "__main__":
    main()
