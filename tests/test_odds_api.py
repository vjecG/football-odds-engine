import io
import json
from datetime import UTC, datetime
from email.message import Message
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

import pytest

from football_engine.ingest import odds_api

CONFIG = {
    "region": "eu",
    "days_ahead": 7,
    "sport_keys": {"X0": "soccer_x", "Y0": "soccer_y"},
}
EVENTS = [{"id": "1", "home_team": "Reds", "away_team": "Blues", "bookmakers": []}]


class FakeResponse(io.BytesIO):
    headers = {"x-requests-last": "1", "x-requests-remaining": "499"}


@pytest.fixture
def api(monkeypatch):
    """Answers with `replies[sport_key]`, or EVENTS, and records the requested URLs."""

    class Api:
        def __init__(self):
            self.replies = {}
            self.urls = []

    api = Api()

    def fake_urlopen(url, timeout):
        api.urls.append(url)
        reply = api.replies.get(url.split("/sports/")[1].split("/")[0], EVENTS)
        if isinstance(reply, Exception):
            raise reply
        return FakeResponse(json.dumps(reply).encode())

    monkeypatch.setattr(odds_api, "urlopen", fake_urlopen)
    return api


def http_error(body):
    url = "https://example.test/?apiKey=SECRET"
    return HTTPError(url, 401, "Unauthorized", Message(), io.BytesIO(body))


def saved(folder):
    return [odds_api.read_snapshot(path) for path in sorted(folder.rglob("*.json.gz"))]


def test_every_league_is_saved_with_time_and_cost(api, tmp_path):
    assert odds_api.collect(CONFIG, tmp_path, "SECRET") == []
    snapshots = saved(tmp_path)
    assert {s["sport_key"] for s in snapshots} == {"soccer_x", "soccer_y"}
    assert snapshots[0]["events"] == EVENTS
    assert snapshots[0]["credits_used"] == 1
    assert snapshots[0]["credits_remaining"] == 499
    assert snapshots[0]["observed_at"].endswith("Z")


def test_started_matches_are_not_requested(api, tmp_path):
    snapshot = odds_api.fetch_snapshot("soccer_x", "eu", 7, "SECRET")
    query = parse_qs(urlparse(api.urls[0]).query)
    assert query["commenceTimeFrom"][0] <= snapshot["observed_at"] < query["commenceTimeTo"][0]


def test_one_failing_league_does_not_stop_the_others(api, tmp_path):
    api.replies["soccer_x"] = URLError("timed out")
    failures = odds_api.collect(CONFIG, tmp_path, "SECRET")
    assert len(failures) == 1
    assert failures[0].startswith("X0")
    assert [s["sport_key"] for s in saved(tmp_path)] == ["soccer_y"]


def test_api_error_explains_itself_without_the_key(api, tmp_path):
    api.replies["soccer_x"] = http_error(b'{"error_code": "OUT_OF_USAGE_CREDITS"}')
    failure = odds_api.collect(CONFIG, tmp_path, "SECRET")[0]
    assert "OUT_OF_USAGE_CREDITS" in failure
    assert "SECRET" not in failure


def test_unexpected_content_is_not_saved(api, tmp_path):
    api.replies["soccer_x"] = {"message": "maintenance"}
    assert "Expected a list" in odds_api.collect(CONFIG, tmp_path, "SECRET")[0]
    assert len(saved(tmp_path)) == 1


def test_no_matches_is_still_recorded(api, tmp_path):
    api.replies = {"soccer_x": [], "soccer_y": []}
    assert odds_api.collect(CONFIG, tmp_path, "SECRET") == []
    assert [s["events"] for s in saved(tmp_path)] == [[], []]


def test_snapshots_are_never_overwritten(tmp_path):
    snapshot = {"observed_at": "2026-12-29T23:00:00Z", "events": []}
    odds_api.save_snapshot(snapshot, "X0", tmp_path)
    with pytest.raises(FileExistsError):
        odds_api.save_snapshot(snapshot | {"events": EVENTS}, "X0", tmp_path)
    assert saved(tmp_path) == [snapshot]


def test_gaps_are_found_per_league(tmp_path):
    def save(league, *times):
        for time in times:
            odds_api.save_snapshot({"observed_at": time, "events": []}, league, tmp_path)

    save("X0", "2026-12-29T06:00:00Z", "2026-12-29T17:00:00Z", "2026-12-30T06:00:00Z")
    save("Y0", "2026-12-29T06:00:00Z", "2026-12-30T06:00:00Z")
    now = datetime(2026, 12, 30, 7, tzinfo=UTC)
    gaps = odds_api.find_gaps(tmp_path, 16, now)
    assert gaps == ["Y0: 24 h without a snapshot after 2026-12-29T06:00:00Z"]


def test_gap_since_the_last_snapshot_is_reported(tmp_path):
    odds_api.save_snapshot({"observed_at": "2026-12-29T06:00:00Z", "events": []}, "X0", tmp_path)
    assert len(odds_api.find_gaps(tmp_path, 16, datetime(2026, 12, 31, tzinfo=UTC))) == 1
