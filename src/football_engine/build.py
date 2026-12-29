"""Raw files -> validated tables -> database."""

import time
import tomllib
from pathlib import Path

import pandas as pd

from football_engine.ingest.football_data import download, parse_matches, parse_odds, read_raw
from football_engine.storage import write_database
from football_engine.validation import (
    check_complete_season,
    check_matches,
    check_odds,
    split_implausible_odds,
)

# The source is a free site run for private users, so downloads are spaced out.
DOWNLOAD_PAUSE_SECONDS = 1


class DataQualityError(Exception):
    """The data failed validation and the database was not updated."""


def build(config_path: Path, data_dir: Path, refresh: bool = False) -> dict[str, int]:
    """Rebuild the database and return the number of rows per table."""
    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    raw_dir = data_dir / "raw" / "football_data"
    known_counts = config.get("known_match_counts", {})

    all_matches, all_odds, problems = [], [], []
    for league in config["leagues"]:
        for season in config["seasons"]:
            is_current = season == config["current_season"]
            key = f"{league}_{season}"

            refresh_file = refresh and is_current
            if refresh_file or not (raw_dir / f"{key}.csv").exists():
                download(league, season, raw_dir, refresh=refresh_file)
                time.sleep(DOWNLOAD_PAUSE_SECONDS)

            raw = read_raw(raw_dir / f"{key}.csv")
            matches = parse_matches(raw, season)
            all_matches.append(matches)
            all_odds.append(parse_odds(raw, season))

            if not is_current:
                found = check_complete_season(matches, known_counts.get(key))
                problems += [f"{key}: {problem}" for problem in found]

    matches = pd.concat(all_matches, ignore_index=True)
    odds, quarantined = split_implausible_odds(pd.concat(all_odds, ignore_index=True))

    # All problems are collected first, so one run shows everything there is to fix.
    problems += check_matches(matches) + check_odds(odds, matches)
    if problems:
        raise DataQualityError("\n".join(problems))

    tables = {"matches": matches, "odds": odds, "quarantined_odds": quarantined}
    write_database(data_dir / "football.duckdb", tables)
    return {name: len(frame) for name, frame in tables.items()}
