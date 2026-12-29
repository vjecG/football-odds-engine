"""DuckDB schema and writing."""

from pathlib import Path

import duckdb
import pandas as pd

SCHEMA = """
CREATE TABLE matches (
    match_id   VARCHAR PRIMARY KEY,
    league     VARCHAR NOT NULL,
    season     VARCHAR NOT NULL,
    kickoff_at TIMESTAMPTZ NOT NULL,
    home_team  VARCHAR NOT NULL,
    away_team  VARCHAR NOT NULL,
    home_goals INTEGER NOT NULL,
    away_goals INTEGER NOT NULL,
    result     VARCHAR NOT NULL CHECK (result IN ('H', 'D', 'A')),
    -- Counted during the match, so only usable as history for later matches.
    home_shots INTEGER,
    away_shots INTEGER,
    home_shots_on_target INTEGER CHECK (home_shots_on_target <= home_shots),
    away_shots_on_target INTEGER CHECK (away_shots_on_target <= away_shots)
);

CREATE TABLE odds (
    match_id  VARCHAR NOT NULL REFERENCES matches (match_id),
    bookmaker VARCHAR NOT NULL,
    snapshot  VARCHAR NOT NULL CHECK (snapshot IN ('pre_closing', 'closing')),
    home_odds DOUBLE NOT NULL,
    draw_odds DOUBLE NOT NULL,
    away_odds DOUBLE NOT NULL,
    PRIMARY KEY (match_id, bookmaker, snapshot)
);

-- Prices that failed the plausibility check, kept so that they can be inspected.
CREATE TABLE quarantined_odds AS FROM odds;
"""


def write_database(path: Path, tables: dict[str, pd.DataFrame]) -> None:
    """Build a new database file and swap it in once it is complete.

    Rebuilding from scratch makes repeated runs give the same result, and a
    failed run leaves the previous database as it was.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)

    with duckdb.connect(str(tmp)) as con:
        con.execute(SCHEMA)
        for name, frame in tables.items():
            con.register("frame", frame)
            con.execute(f"INSERT INTO {name} BY NAME SELECT * FROM frame")
            con.unregister("frame")

    tmp.replace(path)
