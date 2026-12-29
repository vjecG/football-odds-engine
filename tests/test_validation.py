import pandas as pd
import pytest

from football_engine.validation import (
    check_complete_season,
    check_matches,
    check_odds,
    split_implausible_odds,
)


@pytest.fixture
def matches():
    return pd.DataFrame(
        {
            "match_id": ["a", "b"],
            "kickoff_at": pd.to_datetime(["2024-08-16 19:00", "2025-01-11 15:00"], utc=True),
            "home_team": ["Reds", "Blues"],
            "away_team": ["Blues", "Reds"],
            "home_goals": pd.array([2, 0], dtype="Int64"),
            "away_goals": pd.array([1, 0], dtype="Int64"),
            "result": ["H", "D"],
            "home_shots": pd.array([12, 9], dtype="Int64"),
            "away_shots": pd.array([8, 9], dtype="Int64"),
            "home_shots_on_target": pd.array([5, 2], dtype="Int64"),
            "away_shots_on_target": pd.array([3, 0], dtype="Int64"),
        }
    )


@pytest.fixture
def odds():
    return pd.DataFrame(
        {
            "match_id": ["a", "b"],
            "bookmaker": "market_avg",
            "snapshot": "closing",
            "home_odds": [1.9, 2.6],
            "draw_odds": [3.5, 3.2],
            "away_odds": [4.0, 2.8],
        }
    )


def test_clean_data_has_no_problems(matches, odds):
    assert check_matches(matches) == []
    assert check_complete_season(matches) == []
    assert check_odds(odds, matches) == []


def test_duplicates_are_reported(matches):
    assert "duplicate" in check_matches(pd.concat([matches, matches]))[0]


def test_wrong_result_is_reported(matches):
    assert "do not match" in check_matches(matches.assign(result=["A", "D"]))[0]


def test_missing_score_and_kickoff_are_reported(matches):
    matches.loc[0, "home_goals"] = pd.NA
    matches.loc[1, "kickoff_at"] = pd.NaT
    problems = " ".join(check_matches(matches))
    assert "without score" in problems
    assert "without kickoff" in problems


def test_shots_may_be_missing_rarely_but_not_often(matches):
    gap = matches.copy()
    gap.loc[0, "home_shots"] = pd.NA
    assert "1 matches without shot" in check_matches(gap)[0]

    many = pd.concat([gap.iloc[:1]] + [matches.iloc[1:]] * 99, ignore_index=True)
    many["match_id"] = many.index.astype(str)
    assert check_matches(many) == []


def test_incomplete_season_is_reported(matches):
    three_teams = pd.concat([matches, matches.assign(home_team="Greens")])
    assert "expected 6" in check_complete_season(three_teams)[0]


def test_known_count_replaces_the_expected_one(matches):
    assert check_complete_season(matches.iloc[:1], known_count=1) == []
    assert check_complete_season(matches, known_count=1) != []


@pytest.mark.parametrize("away_odds", [40.0, 1.5])
def test_implausible_average_is_set_aside(odds, away_odds):
    odds.loc[0, "away_odds"] = away_odds
    good, bad = split_implausible_odds(odds)
    assert list(good["match_id"]) == ["b"]
    assert list(bad["match_id"]) == ["a"]


def test_market_maximum_may_be_below_one(odds):
    odds = odds.assign(bookmaker="market_max", away_odds=40.0)
    assert split_implausible_odds(odds)[1].empty


def test_odds_of_one_or_less_are_reported(matches, odds):
    odds.loc[0, "home_odds"] = 1.0
    assert "odds <= 1" in check_odds(odds, matches)[0]


def test_missing_closing_odds_are_reported(matches, odds):
    assert "1 matches without" in check_odds(odds.iloc[:1], matches)[0]
