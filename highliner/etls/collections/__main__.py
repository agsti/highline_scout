"""Publish regional scouting-zone collections from precomputed terrain pairs."""

import argparse
from pathlib import Path

from highliner.core import config
from highliner.etls.collections.snapshot import rebuild_collections


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("country")
    parser.add_argument("--data-dir", type=Path, default=config.DATA_DIR)
    args = parser.parse_args()
    if args.country in {"", ".", ".."} or Path(args.country).name != args.country:
        parser.error("Use a country directory name.")
    print(rebuild_collections(args.data_dir / args.country))


if __name__ == "__main__":
    main()
