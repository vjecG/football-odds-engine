"""Command line entry point."""

import argparse
import sys
from pathlib import Path

from football_engine.build import DataQualityError, build


def main() -> None:
    parser = argparse.ArgumentParser(prog="football-engine")
    commands = parser.add_subparsers(dest="command", required=True)

    build_parser = commands.add_parser("build", help="download missing data, rebuild the database")
    build_parser.add_argument("--config", type=Path, default=Path("config/leagues.toml"))
    build_parser.add_argument("--data-dir", type=Path, default=Path("data"))
    build_parser.add_argument(
        "--refresh", action="store_true", help="download the current season again"
    )

    args = parser.parse_args()
    try:
        counts = build(args.config, args.data_dir, args.refresh)
    except DataQualityError as error:
        sys.exit(f"Validation failed, database not updated:\n{error}")

    for table, rows in counts.items():
        print(f"{table}: {rows}")
