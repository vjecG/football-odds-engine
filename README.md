# Football Tactical & Odds Drift Engine

Forecasts football match outcomes without data leakage and compares them with market odds.

**Status:** Phase 2, collecting live odds. Results, shots and odds for the top five European leagues
since 2019/20 are stored in DuckDB; there is no model yet.

## Setup

```
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
```

Download the missing data and build `data/football.duckdb`:

```
.venv\Scripts\football-engine build
```

Add `--refresh` to download the current season again. Leagues and seasons are set in
[config/leagues.toml](config/leagues.toml).

Save the current odds for upcoming matches to `data/raw/odds_api`:

```
.venv\Scripts\football-engine collect-odds
```

This needs a key from [The Odds API](https://the-odds-api.com/) in `.env` as `ODDS_API_KEY=...`
and costs up to one credit per league. A [scheduled workflow](.github/workflows/collect_odds.yml)
does this three times a day and stores the snapshots in a private repository, because the API terms
do not allow redistribution. `football-engine odds-gaps` lists periods without snapshots.

Source data is not included in this repository.

Technical decisions and mistakes: [docs/decisions.md](docs/decisions.md)
