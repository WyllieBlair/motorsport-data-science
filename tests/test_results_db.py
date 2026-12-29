"""Checks on a small made-up season, so no download is needed."""

import json
import sqlite3
from pathlib import Path

import pytest

from racelab import jolpica
from racelab.results_db import create, load, seconds

QUERIES = Path(__file__).parents[1] / "projects" / "01-results-database" / "queries"


@pytest.fixture
def db():
    """1988, when the best 11 scores counted. Prost scores more, Senna wins more."""
    db = create(":memory:")
    db.execute("INSERT INTO circuits VALUES ('monza', 'Monza', 'Monza', 'Italy')")
    db.executemany("INSERT INTO drivers VALUES (?, ?, NULL)", [("senna", "Ayrton Senna"), ("prost", "Alain Prost")])
    db.execute("INSERT INTO constructors VALUES ('mclaren', 'McLaren', NULL)")
    db.execute("INSERT INTO scoring_rules VALUES (1988, 1, 16, 11)")
    for n in range(1, 17):
        db.execute("INSERT INTO races VALUES (?, 1988, ?, 'Race', '1988-01-01', 'monza')", (n, n))
        senna, prost = (9, 6) if n <= 8 else (6, 9) if n <= 15 else (0, 9)
        for driver, points in (("senna", senna), ("prost", prost)):
            db.execute("INSERT INTO results VALUES (NULL, ?, 'race', ?, 'mclaren', '1', 1, ?, 1, ?, 50, 'Finished')",
                       (n, driver, 1 if points == 9 else 2, points))
    return db


def points(db, driver):
    return db.execute("SELECT total_points, counted_points FROM season_points WHERE driver_id = ?",
                      (driver,)).fetchone()


def test_only_the_best_scores_count(db):
    assert points(db, "senna") == (8 * 9 + 7 * 6, 8 * 9 + 3 * 6)
    assert points(db, "prost") == (8 * 6 + 8 * 9, 8 * 9 + 3 * 6)


def test_split_seasons_count_each_part_separately(db):
    db.execute("DELETE FROM scoring_rules")
    db.executemany("INSERT INTO scoring_rules VALUES (1988, ?, ?, ?)", [(1, 8, 2), (9, 16, 1)])
    assert points(db, "senna")[1] == 2 * 9 + 6


def test_two_shared_cars_in_one_race_count_once(db):
    db.execute("INSERT INTO results VALUES (NULL, 1, 'race', 'senna', 'mclaren', '2', 5, 3, 1, 4, 50, 'Finished')")
    assert points(db, "senna") == (8 * 9 + 7 * 6, 8 * 9 + 3 * 6)


def test_sprint_points_are_added_to_the_race(db):
    db.execute("INSERT INTO results VALUES (NULL, 1, 'sprint', 'senna', 'mclaren', '1', 1, 1, 1, 8, 20, 'Finished')")
    assert points(db, "senna")[0] == 8 * 9 + 7 * 6 + 8


def test_every_score_counts_without_a_rule(db):
    db.execute("DELETE FROM scoring_rules")
    total, counted = points(db, "prost")
    assert total == counted


def test_results_need_a_known_driver(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO results VALUES (NULL, 1, 'race', 'nobody', 'mclaren', '1', 1, 1, 1, 9, 50, 'Finished')")


@pytest.mark.parametrize("path", sorted(QUERIES.glob("*.sql")), ids=lambda p: p.stem)
def test_queries_run(db, path):
    db.execute(path.read_text(encoding="utf-8")).fetchall()


def test_lap_times():
    assert seconds("1:23.456") == 83.456
    assert seconds("59.1") == 59.1
    assert seconds("") is None and seconds(None) is None


def test_loads_the_api_format(tmp_path, monkeypatch):
    race = {"season": "2021", "round": "1", "raceName": "Test GP", "date": "2021-03-28",
            "Circuit": {"circuitId": "monza", "circuitName": "Monza",
                        "Location": {"locality": "Monza", "country": "Italy"}}}
    driver = {"driverId": "ham", "givenName": "Lewis", "familyName": "Hamilton"}
    team = {"constructorId": "merc", "name": "Mercedes"}
    result = {"Driver": driver, "Constructor": team, "number": "44", "grid": "2", "position": "1",
              "positionText": "1", "points": "25", "laps": "56", "status": "Finished"}
    standing = {"position": "1", "points": "25", "wins": "1"}
    answers = {
        "races": {"RaceTable": {"Races": [race]}},
        "circuits": {"CircuitTable": {"Circuits": [race["Circuit"]]}},
        "drivers": {"DriverTable": {"Drivers": [driver]}},
        "constructors": {"ConstructorTable": {"Constructors": [team]}},
        "results": {"RaceTable": {"Races": [{**race, "Results": [result]}]}},
        "sprint": {"RaceTable": {"Races": []}},
        "qualifying": {"RaceTable": {"Races": [{**race, "QualifyingResults": [
            {"Driver": driver, "Constructor": team, "position": "2", "Q1": "1:23.456", "Q2": ""}]}]}},
        "2021-driverstandings": {"StandingsTable": {"StandingsLists": [
            {"DriverStandings": [{**standing, "Driver": driver}]}]}},
        "2021-constructorstandings": {"StandingsTable": {"StandingsLists": [
            {"ConstructorStandings": [{**standing, "Constructor": team}]}]}},
    }
    monkeypatch.setattr(jolpica, "CACHE", tmp_path)
    for name, body in answers.items():
        (tmp_path / f"{name}-0.json").write_text(json.dumps({"MRData": {"total": "1", **body}}))
    db = create(":memory:")
    load(db)
    assert db.execute("SELECT position, grid, points FROM results").fetchall() == [(1, 2, 25.0)]
    assert db.execute("SELECT q1, q2 FROM qualifying").fetchall() == [(83.456, None)]
    assert db.execute("SELECT counted_points FROM season_points").fetchall() == [(25.0,)]
