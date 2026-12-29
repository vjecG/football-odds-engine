import duckdb
import pytest

from football_engine.build import DataQualityError, build

HEADER = (
    "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HS,AS,HST,AST,"
    "AvgH,AvgD,AvgA,AvgCH,AvgCD,AvgCA\n"
)
FIRST = "X0,16/08/2024,20:00,Reds,Blues,2,1,H,12,8,5,3,2.0,3.4,3.8,1.9,3.5,4.0\n"
SECOND = "X0,11/01/2025,15:00,Blues,Reds,0,0,D,9,9,2,0,2.5,3.2,2.9,2.6,3.2,2.8\n"
CONFIG = 'leagues = ["X0"]\nseasons = ["2425"]\ncurrent_season = "2526"\n'


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network used")

    monkeypatch.setattr("football_engine.ingest.football_data.urlopen", fail)


@pytest.fixture
def project(tmp_path):
    (tmp_path / "raw" / "football_data").mkdir(parents=True)
    (tmp_path / "leagues.toml").write_text(CONFIG)
    write_csv(tmp_path, FIRST + SECOND)
    return tmp_path


def write_csv(project, rows):
    path = project / "raw" / "football_data" / "X0_2425.csv"
    path.write_text(HEADER + rows, encoding="utf-8-sig")


def run(project):
    return build(project / "leagues.toml", project)


def query(project, sql):
    with duckdb.connect(str(project / "football.duckdb"), read_only=True) as con:
        return con.execute(sql).fetchall()


def test_build_writes_all_tables(project):
    assert run(project) == {"matches": 2, "odds": 4, "quarantined_odds": 0}
    assert query(project, "SELECT count(*) FROM matches") == [(2,)]
    assert query(project, "SELECT count(*) FROM odds") == [(4,)]


def test_rebuild_gives_identical_data(project):
    run(project)
    sql = "SELECT * EXCLUDE kickoff_at, epoch(kickoff_at) FROM matches ORDER BY match_id"
    before = query(project, sql)
    run(project)
    after = query(project, sql)
    assert before == after


def test_kickoff_is_stored_as_the_right_instant(project):
    run(project)
    sql = "SELECT min(kickoff_at) = TIMESTAMPTZ '2024-08-16 19:00:00+00' FROM matches"
    assert query(project, sql) == [(True,)]


def test_shots_are_stored(project):
    run(project)
    sql = "SELECT home_shots, away_shots_on_target FROM matches WHERE home_team = 'Reds'"
    assert query(project, sql) == [(12, 3)]


def test_failed_validation_keeps_the_previous_database(project):
    run(project)
    write_csv(project, FIRST)
    with pytest.raises(DataQualityError, match="X0_2425: 1 matches, expected 2"):
        run(project)
    assert query(project, "SELECT count(*) FROM matches") == [(2,)]


def test_known_short_season_is_accepted(project):
    write_csv(project, FIRST)
    (project / "leagues.toml").write_text(CONFIG + "[known_match_counts]\nX0_2425 = 1\n")
    assert run(project)["matches"] == 1


def test_implausible_average_is_quarantined(project):
    write_csv(project, FIRST.replace("2.0,3.4,3.8", "2.0,3.4,38") + SECOND)
    assert run(project) == {"matches": 2, "odds": 3, "quarantined_odds": 1}
    assert query(project, "SELECT away_odds FROM quarantined_odds") == [(38.0,)]
