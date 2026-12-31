"""Checks on the timing store, using small made-up sessions and no network."""

import json
import sqlite3

import pandas as pd
import pytest

from racelab import openf1, timing

START = pd.Timestamp("2027-03-14T15:00:00Z")
SESSION = {"session_key": 7, "session_name": "Race", "year": 2027, "circuit_short_name": "Anywhere",
           "date_start": START.isoformat(), "date_end": (START + pd.Timedelta(hours=2)).isoformat(),
           "is_cancelled": False}
LATER = (START + pd.Timedelta(hours=5)).timestamp()


def at(seconds):
    return (START + pd.Timedelta(seconds=seconds)).isoformat()


def race():
    """Two cars, six 100 s laps. Car 1 changes tyres after lap 3, car 2 only passes through the pit lane."""
    return {
        "drivers": [{"driver_number": n, "name_acronym": code, "full_name": code, "team_name": "Team"}
                    for n, code in ((1, "AAA"), (2, "BBB"))],
        "laps": [{"driver_number": car, "lap_number": lap, "date_start": at(100 * (lap - 1)), "lap_duration": 100.0,
                  "is_pit_out_lap": lap == 4} for car in (1, 2) for lap in range(1, 7)],
        "stints": [{"driver_number": n, "stint_number": s, "lap_start": a, "lap_end": b, "compound": c,
                    "tyre_age_at_start": age} for n, s, a, b, c, age in
                   ((1, 1, 1, 3, "SOFT", 2), (1, 2, 4, 6, "HARD", 0), (2, 1, 1, 3, "HARD", 0), (2, 2, 4, 6, "HARD", 3))],
        "pit": [{"driver_number": n, "lap_number": 3, "lane_duration": 22.5} for n in (1, 2)],
        "race_control": [
            {"date": at(510), "lap_number": 6, "flag": "YELLOW", "scope": "Track", "sector": None, "message": "YELLOW"},
            {"date": at(520), "lap_number": 6, "flag": "CLEAR", "scope": "Track", "sector": None, "message": "CLEAR"}],
    }


def source(tables, sessions=(SESSION,), asked=None):
    """Answer as OpenF1 would. A missing or empty table has no data."""
    def fetch(endpoint, fresh=False, **params):
        if asked is not None:
            asked.append((endpoint, fresh))
        if endpoint == "sessions":
            return json.dumps([s for s in sessions if s["session_name"] == params["session_name"]]).encode()
        return json.dumps(tables[endpoint]).encode() if tables.get(endpoint) else None
    return fetch


@pytest.fixture
def db():
    return timing.connect(":memory:")


def faults(db):
    return {(f, n, lap) for f, n, lap in db.execute("SELECT fault, number, lap FROM faults")}


def count(db, table):
    return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_a_session_loads_once_and_a_changed_one_is_replaced(db):
    tables = race()
    assert timing.load(db, SESSION, source(tables)) == "loaded"
    assert timing.load(db, SESSION, source(tables)) == "unchanged"
    tables["laps"][5]["lap_duration"] = 99.0
    tables["laps"].pop(0)
    assert timing.load(db, SESSION, source(tables)) == "replaced"
    assert count(db, "laps") == 11 and count(db, "sessions") == 1 and count(db, "loads") == 5
    assert db.execute("SELECT seconds FROM laps WHERE number = 1 AND lap = 6").fetchone() == (99.0,)


def test_only_a_visit_with_new_tyres_is_a_stop(db):
    timing.load(db, SESSION, source(race()))
    assert db.execute("SELECT code, lap, lane_seconds, stop FROM stops").fetchall() == [("AAA", 3, 22.5, 1)]
    assert faults(db) == {("kept its tyres", 2, 3)}


def test_a_broken_answer_changes_nothing(db):
    timing.load(db, SESSION, source(race()))
    before = db.execute("SELECT * FROM laps").fetchall(), faults(db)
    broken = race()
    broken["laps"].append({**broken["laps"][0], "driver_number": 99})  # a car that is not in the race
    with pytest.raises(sqlite3.IntegrityError):
        timing.load(db, SESSION, source(broken))
    assert (db.execute("SELECT * FROM laps").fetchall(), faults(db)) == before
    assert timing.load(db, SESSION, source(race())) == "unchanged"


def test_data_the_source_has_lost_is_kept(db):
    timing.load(db, SESSION, source(race()))
    with pytest.raises(timing.NoData, match="laps"):
        timing.load(db, SESSION, source({**race(), "laps": []}))
    assert count(db, "laps") == 12


def test_a_race_with_too_few_laps_is_held(db):
    tables = race()
    tables["laps"] = [lap for lap in tables["laps"] if lap["driver_number"] == 1 or lap["lap_number"] in (1, 6)]
    timing.load(db, SESSION, source(tables))
    assert {("missing lap", 2, lap) for lap in (2, 3, 4)} <= faults(db)
    assert ("too much missing", None, None) in faults(db) and timing.ready(db, 2027) == []


def test_the_lap_a_car_retires_on_is_not_missing(db):
    tables = race()
    tables["laps"][-1]["lap_duration"] = None
    timing.load(db, SESSION, source(tables))
    assert faults(db) == {("kept its tyres", 2, 3)} and timing.ready(db, 2027) == [(7, "Anywhere")]


def test_the_lap_back_to_the_pits_is_not_checked(db):
    tables = race()
    tables["laps"][5] |= {"date_start": at(900), "lap_duration": None}
    timing.load(db, SESSION, source(tables))
    assert faults(db) == {("kept its tyres", 2, 3)}


def test_broken_clocks_and_stints_are_found(db):
    tables = race()
    tables["laps"][1]["lap_duration"] = 95.0
    tables["stints"][1]["lap_start"] = 5
    tables["stints"][3]["lap_start"] = 3
    tables["stints"][0]["compound"] = None
    timing.load(db, SESSION, source(tables))
    assert {("clock jump", 1, 2), ("stint gap", 1, 5), ("stint overlap", 2, 3), ("unknown tyre", 1, 1)} <= faults(db)


def test_a_stopped_race_is_not_a_clock_jump(db):
    tables = race()
    for lap in tables["laps"]:
        if lap["lap_number"] == 6:
            lap["date_start"] = at(2500)
    timing.load(db, SESSION, source(tables))
    assert ("clock jump", 1, 5) in faults(db)
    tables["race_control"].insert(0, {"date": at(450), "lap_number": 5, "flag": None, "scope": None, "sector": None,
                                      "message": "RED FLAG"})  # as worded in 2026
    timing.load(db, SESSION, source(tables))
    assert not any(fault == "clock jump" for fault, *_ in faults(db))


def test_missing_answers_are_named(db):
    timing.load(db, SESSION, source({**race(), "pit": []}))
    assert faults(db) == {("no pit data", None, None)} and timing.ready(db, 2027)
    timing.load(db, {**SESSION, "session_key": 8, "circuit_short_name": "Nowhere"}, source({}))
    assert ("no timing", None, None) in faults(db) and timing.ready(db, 2027) == [(7, "Anywhere")]


@pytest.mark.parametrize("without", [None, "pit"])
def test_the_store_gives_the_same_laps_as_the_source(db, without):
    tables = {**race(), without: []}
    timing.load(db, SESSION, source(tables))
    frames = [pd.DataFrame(tables[e]) for e in ("laps", "stints", "drivers", "pit", "race_control")]
    frames[3] = frames[3] if len(frames[3]) else None
    direct = openf1.tidy_laps("2027 Anywhere", *frames)
    pd.testing.assert_frame_equal(timing.race_laps(db, 7), direct, check_dtype=False)


def test_the_export_marks_held_races_and_skips_empty_ones(db, tmp_path):
    timing.load(db, SESSION, source(race()))
    timing.load(db, {**SESSION, "session_key": 8, "circuit_short_name": "Nowhere"}, source({}))
    short = race()
    short["laps"] = short["laps"][:2] + short["laps"][5:]
    timing.load(db, {**SESSION, "session_key": 9, "circuit_short_name": "Short"}, source(short))
    assert timing.export(db, tmp_path) == 2
    listed = json.loads((tmp_path / "races.json").read_text())
    assert [(r["circuit"], r["held"]) for r in listed] == [("Anywhere", False), ("Short", True)]
    saved = json.loads((tmp_path / "7.json").read_text())
    assert set(saved) == {"laps", "stints", "drivers", "pits", "messages"} and len(saved["laps"]) == 12
    assert pd.Timestamp(saved["laps"][1]["date_start"]) == START + pd.Timedelta(seconds=100)


def test_a_stuck_speed_sensor_is_found(db):
    qualifying = {**SESSION, "session_name": "Qualifying"}
    lap = {"driver_number": 1, "lap_number": 2, "date_start": at(0), "lap_duration": 20.0, "is_pit_out_lap": False,
           "duration_sector_1": 7.0, "duration_sector_2": 7.0, "duration_sector_3": 6.0}
    car = [{"date": at(t / 4), "speed": 100 + t if t < 40 else 140, "throttle": 50, "brake": 0, "n_gear": 5,
            "rpm": 9000} for t in range(80)]
    tables = {"drivers": race()["drivers"], "laps": [lap], "car_data": car}
    timing.load(db, qualifying, source(tables))
    assert faults(db) == {("frozen speed", 1, 2)} and count(db, "telemetry") == 80


def test_only_finished_sessions_load_and_new_ones_are_asked_for_again(db):
    asked = []
    sessions = [SESSION, {**SESSION, "session_key": 8, "circuit_short_name": "Off", "is_cancelled": True},
                {**SESSION, "session_key": 9, "circuit_short_name": "Next", "date_end": at(9e6)}]
    fetch = source(race(), sessions, asked)
    assert timing.update(db, (2027,), fetch, now=LATER) == {"loaded": 1, "replaced": 0, "unchanged": 0, "kept": 0}
    assert all(fresh for _, fresh in asked)  # both the list and a race from today can still change
    asked.clear()
    assert timing.update(db, (2027,), fetch, now=LATER + timing.SETTLE)["unchanged"] == 1
    assert ("laps", False) in asked and ("sessions", True) in asked
