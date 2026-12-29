"""Data quality checks. Each check returns a list of problems, empty when all is well."""

import pandas as pd

# Sum of 1/odds for the market average. Below 1 is an arbitrage, which an average
# of bookmakers should never offer; far above 1 points to a broken price.
AVG_OVERROUND_RANGE = (1.0, 1.15)

# A few broken values are normal for this source, a systematic gap is not.
MAX_MISSING_CLOSING_SHARE = 0.01
MAX_MISSING_SHOTS_SHARE = 0.01

PRICES = ["home_odds", "draw_odds", "away_odds"]
SHOTS = ["home_shots", "away_shots", "home_shots_on_target", "away_shots_on_target"]


def check_matches(matches: pd.DataFrame) -> list[str]:
    problems = []

    duplicates = matches["match_id"].duplicated().sum()
    if duplicates:
        problems.append(f"{duplicates} duplicate match_id")

    no_kickoff = matches["kickoff_at"].isna().sum()
    if no_kickoff:
        problems.append(f"{no_kickoff} matches without kickoff time")

    no_score = matches[["home_goals", "away_goals"]].isna().any(axis=1)
    if no_score.any():
        problems.append(f"{no_score.sum()} matches without score")

    played = matches[~no_score]
    diff = played["home_goals"] - played["away_goals"]
    expected = diff.map(lambda d: "H" if d > 0 else "A" if d < 0 else "D")
    mismatches = (expected != played["result"]).sum()
    if mismatches:
        problems.append(f"{mismatches} results do not match the score")

    no_shots = matches[SHOTS].isna().any(axis=1).sum()
    if no_shots > MAX_MISSING_SHOTS_SHARE * len(matches):
        problems.append(f"{no_shots} matches without shot counts")

    return problems


def check_complete_season(matches: pd.DataFrame, known_count: int | None = None) -> list[str]:
    """For finished seasons: every team hosts every other team once.

    `known_count` replaces that expectation for seasons that ended early.
    """
    teams = pd.concat([matches["home_team"], matches["away_team"]]).nunique()
    expected = teams * (teams - 1) if known_count is None else known_count
    if len(matches) != expected:
        return [f"{len(matches)} matches, expected {expected} for {teams} teams"]
    return []


def split_implausible_odds(odds: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Separate market average rows whose overround cannot be right.

    One wrong bookmaker price is enough to distort the average. We cannot know
    the true value, so the row is set aside instead of being corrected.
    """
    overround = (1 / odds[PRICES]).sum(axis=1)
    bad = (odds["bookmaker"] == "market_avg") & ~overround.between(*AVG_OVERROUND_RANGE)
    return odds[~bad].reset_index(drop=True), odds[bad].reset_index(drop=True)


def check_odds(odds: pd.DataFrame, matches: pd.DataFrame) -> list[str]:
    problems = []

    impossible = (odds[PRICES] <= 1).any(axis=1).sum()
    if impossible:
        problems.append(f"{impossible} rows with odds <= 1")

    # The benchmark needs a closing price for practically every match.
    benchmark = (odds["bookmaker"] == "market_avg") & (odds["snapshot"] == "closing")
    missing = (~matches["match_id"].isin(odds.loc[benchmark, "match_id"])).sum()
    if missing > MAX_MISSING_CLOSING_SHARE * len(matches):
        problems.append(f"{missing} matches without market average closing odds")

    return problems
