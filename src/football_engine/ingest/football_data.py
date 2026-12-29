"""Results and 1X2 odds from football-data.co.uk."""

from pathlib import Path
from urllib.request import urlopen

import pandas as pd

BASE_URL = "https://www.football-data.co.uk/mmz4281"
SOURCE_TZ = "Europe/London"

# Column prefix in the CSV -> (bookmaker, snapshot).
# Bookmakers come and go between seasons, so a missing prefix is normal.
ODDS_PREFIXES = {
    "Avg": ("market_avg", "pre_closing"),
    "AvgC": ("market_avg", "closing"),
    "Max": ("market_max", "pre_closing"),
    "MaxC": ("market_max", "closing"),
    "PS": ("pinnacle", "pre_closing"),
    "PSC": ("pinnacle", "closing"),
    "BFE": ("betfair_exchange", "pre_closing"),
    "BFEC": ("betfair_exchange", "closing"),
}


def check_payload(payload: bytes) -> None:
    """Reject anything that is not a match CSV.

    A site under maintenance can answer HTTP 200 with an HTML page, so the
    status code alone does not prove that we received data.
    """
    if not payload.removeprefix(b"\xef\xbb\xbf").startswith(b"Div,"):
        raise ValueError(f"Not a football-data.co.uk CSV, starts with {payload[:40]!r}")


def download(league: str, season: str, raw_dir: Path, refresh: bool = False) -> Path:
    """Save the untouched source file. Reuses the local copy unless `refresh` is set."""
    path = raw_dir / f"{league}_{season}.csv"
    if path.exists() and not refresh:
        return path

    with urlopen(f"{BASE_URL}/{season}/{league}.csv", timeout=30) as response:
        payload = response.read()
    check_payload(payload)

    # Write to a temporary file first: an interrupted run must not leave a
    # half-written file that the next run would treat as valid.
    raw_dir.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(payload)
    tmp.replace(path)
    return path


def read_raw(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path, encoding="utf-8-sig")
    return raw.dropna(subset=["HomeTeam", "AwayTeam"]).reset_index(drop=True)


def _match_ids(raw: pd.DataFrame, season: str) -> pd.Series:
    # No date in the key: postponed matches change date but stay the same match.
    return raw["Div"] + "_" + season + "_" + raw["HomeTeam"] + "_" + raw["AwayTeam"]


def _parse_shots(raw: pd.DataFrame) -> pd.DataFrame:
    """Shot counts, blank for a match where shots on target exceed all shots.

    We cannot tell which of the numbers is wrong, so none of them is used.
    """
    columns = {
        "HS": "home_shots",
        "AS": "away_shots",
        "HST": "home_shots_on_target",
        "AST": "away_shots_on_target",
    }
    shots = raw[list(columns)].rename(columns=columns).astype("Int64")
    possible = (shots["home_shots_on_target"] <= shots["home_shots"]) & (
        shots["away_shots_on_target"] <= shots["away_shots"]
    )
    return shots.where(possible.fillna(False).astype(bool))


def parse_matches(raw: pd.DataFrame, season: str) -> pd.DataFrame:
    """One row per match, with kickoff in UTC."""
    local = pd.to_datetime(raw["Date"] + " " + raw["Time"], format="%d/%m/%Y %H:%M")
    matches = pd.DataFrame(
        {
            "match_id": _match_ids(raw, season),
            "league": raw["Div"],
            "season": season,
            "kickoff_at": local.dt.tz_localize(SOURCE_TZ).dt.tz_convert("UTC"),
            "home_team": raw["HomeTeam"],
            "away_team": raw["AwayTeam"],
            "home_goals": raw["FTHG"].astype("Int64"),
            "away_goals": raw["FTAG"].astype("Int64"),
            "result": raw["FTR"],
        }
    )
    return matches.join(_parse_shots(raw))


def parse_odds(raw: pd.DataFrame, season: str) -> pd.DataFrame:
    """One row per match, bookmaker and snapshot. Incomplete 1X2 triples are dropped."""
    match_ids = _match_ids(raw, season)
    frames = []
    for prefix, (bookmaker, snapshot) in ODDS_PREFIXES.items():
        columns = [f"{prefix}{outcome}" for outcome in "HDA"]
        if not set(columns) <= set(raw.columns):
            continue
        odds = raw[columns].set_axis(["home_odds", "draw_odds", "away_odds"], axis=1)
        odds.insert(0, "match_id", match_ids)
        odds.insert(1, "bookmaker", bookmaker)
        odds.insert(2, "snapshot", snapshot)
        frames.append(odds.dropna())
    if not frames:
        raise ValueError("No known 1X2 odds columns found")
    return pd.concat(frames, ignore_index=True)
