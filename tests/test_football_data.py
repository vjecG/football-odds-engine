import pandas as pd
import pytest

from football_engine.ingest.football_data import (
    check_payload,
    download,
    parse_matches,
    parse_odds,
    read_raw,
)
from football_engine.validation import SHOTS

# Invented teams and prices: the real source files are not redistributed.
CSV = (
    "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,AvgH,AvgD,AvgA,AvgCH,AvgCD,AvgCA,PSH,PSD,PSA,"
    "HS,AS,HST,AST\n"
    "X0,16/08/2024,20:00,Reds,Blues,2,1,H,2.0,3.4,3.8,1.9,3.5,4.0,2.05,3.5,3.9,12,8,5,3\n"
    "X0,11/01/2025,15:00,Blues,Reds,0,0,D,2.5,3.2,2.9,2.6,3.2,2.8,,,,9,9,2,0\n"
    ",,,,,,,,,,,,,,,,,,,,\n"
)


@pytest.fixture
def raw(tmp_path):
    path = tmp_path / "X0_2425.csv"
    path.write_text(CSV, encoding="utf-8-sig")
    return read_raw(path)


def test_blank_rows_are_dropped(raw):
    assert len(raw) == 2


def test_kickoff_is_utc_in_summer_and_winter(raw):
    kickoff = parse_matches(raw, "2425")["kickoff_at"]
    assert kickoff[0] == pd.Timestamp("2024-08-16 19:00", tz="UTC")
    assert kickoff[1] == pd.Timestamp("2025-01-11 15:00", tz="UTC")


def test_match_id_survives_postponement(raw):
    before = parse_matches(raw, "2425")["match_id"]
    after = parse_matches(raw.assign(Date="01/03/2025"), "2425")["match_id"]
    assert before.equals(after)


def test_shots_are_assigned_to_the_right_side(raw):
    assert parse_matches(raw, "2425").loc[0, SHOTS].tolist() == [12, 8, 5, 3]


@pytest.mark.parametrize("wrong", [{"HST": 13}, {"AST": 9}, {"HS": None}])
def test_impossible_or_missing_shots_blank_only_that_match(raw, wrong):
    for column, value in wrong.items():
        raw.loc[0, column] = value
    matches = parse_matches(raw, "2425")
    assert matches.loc[0, SHOTS].isna().all()
    assert matches.loc[1, SHOTS].tolist() == [9, 9, 2, 0]
    assert matches.loc[0, "home_goals"] == 2


def test_closing_and_pre_closing_odds_are_kept_apart(raw):
    odds = parse_odds(raw, "2425").set_index(["match_id", "bookmaker", "snapshot"])["home_odds"]
    assert odds["X0_2425_Reds_Blues", "market_avg", "pre_closing"] == 2.0
    assert odds["X0_2425_Reds_Blues", "market_avg", "closing"] == 1.9


def test_missing_bookmaker_prices_are_dropped(raw):
    odds = parse_odds(raw, "2425")
    assert (odds["bookmaker"] == "pinnacle").sum() == 1


def test_missing_bookmaker_columns_are_tolerated(raw):
    odds = parse_odds(raw.drop(columns=["PSH", "PSD", "PSA"]), "2425")
    assert set(odds["bookmaker"]) == {"market_avg"}


def test_no_known_odds_columns_is_an_error(raw):
    with pytest.raises(ValueError, match="No known"):
        parse_odds(raw[["Div", "HomeTeam", "AwayTeam"]], "2425")


def test_html_payload_is_rejected():
    with pytest.raises(ValueError, match="Not a football-data"):
        check_payload(b"<!DOCTYPE html><p>We will come back soon</p>")


@pytest.mark.parametrize("prefix", [b"", b"\xef\xbb\xbf"])
def test_csv_payload_is_accepted(prefix):
    check_payload(prefix + b"Div,Date,Time")


def test_existing_file_is_not_downloaded_again(tmp_path, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("network used")

    monkeypatch.setattr("football_engine.ingest.football_data.urlopen", no_network)
    path = tmp_path / "X0_2425.csv"
    path.write_text(CSV)
    assert download("X0", "2425", tmp_path) == path
