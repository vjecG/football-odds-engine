# Football Tactical & Odds Drift Engine

Forecasts football match outcomes without data leakage and compares them with market odds.

**Status:** Phase 1, data foundation. Results, shots and odds for the top five European leagues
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

Source data is not included in this repository.

Technical decisions and mistakes: [docs/decisions.md](docs/decisions.md)
