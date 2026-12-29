"""Snapshots of upcoming 1X2 odds from The Odds API."""

import gzip
import json
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

BASE_URL = "https://api.the-odds-api.com/v4/sports"


class OddsApiError(Exception):
    """The API refused the request or did not return odds."""


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_snapshot(sport_key: str, region: str, days_ahead: int, api_key: str) -> dict:
    """Return the untouched response together with when it was seen and what it cost."""
    now = datetime.now(UTC)
    query = urlencode(
        {
            "apiKey": api_key,
            "regions": region,
            "markets": "h2h",
            "oddsFormat": "decimal",
            # Only matches that have not started: in-play prices already reflect the score.
            "commenceTimeFrom": _iso(now),
            "commenceTimeTo": _iso(now + timedelta(days=days_ahead)),
        }
    )
    try:
        with urlopen(f"{BASE_URL}/{sport_key}/odds?{query}", timeout=30) as response:
            events = json.load(response)
            headers = response.headers
    except HTTPError as error:
        # The body says why, for example an invalid key or no credits left.
        # The URL is never included in messages because it contains the key.
        body = error.read(300).decode(errors="replace")
        raise OddsApiError(f"HTTP {error.code}: {body}") from None

    if not isinstance(events, list):
        raise OddsApiError(f"Expected a list of matches, got {type(events).__name__}")

    return {
        # Taken after the response arrived, so we never claim to have known prices earlier.
        "observed_at": _iso(datetime.now(UTC)),
        "sport_key": sport_key,
        "credits_used": _to_int(headers.get("x-requests-last")),
        "credits_remaining": _to_int(headers.get("x-requests-remaining")),
        "events": events,
    }


def _to_int(value: str | None) -> int | None:
    return None if value is None else int(float(value))


def save_snapshot(snapshot: dict, league: str, out_dir: Path) -> Path:
    """Write one new file per league and moment. Existing snapshots are never changed."""
    observed_at = datetime.fromisoformat(snapshot["observed_at"])
    folder = out_dir / f"{observed_at:%Y-%m}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{observed_at:%Y%m%dT%H%M%SZ}_{league}.json.gz"
    if path.exists():
        raise FileExistsError(path)

    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(snapshot).encode()))
    tmp.replace(path)
    return path


def read_snapshot(path: Path) -> dict:
    return json.loads(gzip.decompress(path.read_bytes()))


def find_gaps(out_dir: Path, max_hours: float, now: datetime) -> list[str]:
    """List periods longer than `max_hours` without a snapshot, for each league.

    Scheduled runs can be skipped without any error, so the files themselves
    are the only proof that a run happened.
    """
    seen: dict[str, list[datetime]] = {}
    for path in sorted(out_dir.rglob("*.json.gz")):
        moment, league = path.name.removesuffix(".json.gz").split("_")
        parsed = datetime.strptime(moment, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        seen.setdefault(league, []).append(parsed)

    gaps = []
    for league, times in seen.items():
        for start, end in pairwise([*sorted(times), now]):
            hours = (end - start).total_seconds() / 3600
            if hours > max_hours:
                gaps.append(f"{league}: {hours:.0f} h without a snapshot after {_iso(start)}")
    return gaps


def collect(config: dict, out_dir: Path, api_key: str) -> list[str]:
    """Save a snapshot for every league and return the failures.

    A lost snapshot cannot be recovered later, so one failing league must not
    stop the others.
    """
    failures = []
    for league, sport_key in config["sport_keys"].items():
        try:
            snapshot = fetch_snapshot(sport_key, config["region"], config["days_ahead"], api_key)
            save_snapshot(snapshot, league, out_dir)
        except (OddsApiError, OSError, ValueError) as error:
            failures.append(f"{league}: {error}")
            continue
        print(
            f"{league}: {len(snapshot['events'])} matches at {snapshot['observed_at']}, "
            f"credits used {snapshot['credits_used']}, remaining {snapshot['credits_remaining']}"
        )
    return failures
