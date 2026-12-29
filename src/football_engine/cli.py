"""Command line entry point."""

import argparse
import os
import sys
import tomllib
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

from football_engine.build import DataQualityError, build
from football_engine.ingest.odds_api import collect, find_gaps


def run_build(args: argparse.Namespace) -> None:
    try:
        counts = build(args.config, args.data_dir, args.refresh)
    except DataQualityError as error:
        sys.exit(f"Validation failed, database not updated:\n{error}")

    for table, rows in counts.items():
        print(f"{table}: {rows}")


def run_collect_odds(args: argparse.Namespace) -> None:
    # Locally the key comes from .env, in GitHub Actions from the environment.
    load_dotenv(".env")
    api_key = os.environ.get("ODDS_API_KEY")
    if not api_key:
        sys.exit("ODDS_API_KEY is not set")

    config = tomllib.loads(args.config.read_text(encoding="utf-8"))["odds_api"]
    failures = collect(config, args.out, api_key)
    if failures:
        sys.exit("Some snapshots are missing:\n" + "\n".join(failures))


def run_odds_gaps(args: argparse.Namespace) -> None:
    gaps = find_gaps(args.out, args.max_hours, datetime.now(UTC))
    print("\n".join(gaps) if gaps else "No gaps")


def main() -> None:
    parser = argparse.ArgumentParser(prog="football-engine")
    parser.add_argument("--config", type=Path, default=Path("config/leagues.toml"))
    commands = parser.add_subparsers(dest="command", required=True)

    build_parser = commands.add_parser("build", help="download missing data, rebuild the database")
    build_parser.add_argument("--data-dir", type=Path, default=Path("data"))
    build_parser.add_argument(
        "--refresh", action="store_true", help="download the current season again"
    )
    build_parser.set_defaults(run=run_build)

    collect_parser = commands.add_parser("collect-odds", help="save current odds, uses API credits")
    collect_parser.add_argument("--out", type=Path, default=Path("data/raw/odds_api"))
    collect_parser.set_defaults(run=run_collect_odds)

    gaps_parser = commands.add_parser("odds-gaps", help="list periods without odds snapshots")
    gaps_parser.add_argument("--out", type=Path, default=Path("data/raw/odds_api"))
    # The longest planned pause is 13 hours overnight, plus time for delayed runs.
    gaps_parser.add_argument("--max-hours", type=float, default=16)
    gaps_parser.set_defaults(run=run_odds_gaps)

    args = parser.parse_args()
    args.run(args)
