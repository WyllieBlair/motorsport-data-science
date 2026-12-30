"""Checks on loading OpenF1 data, using small made-up tables and no network."""

import json
from urllib.error import HTTPError

import numpy as np
import pandas as pd
import pytest

from racelab import openf1

START = pd.Timestamp("2024-06-01T12:00:00Z")
DRIVERS = pd.DataFrame({"driver_number": [1, 2, 3], "name_acronym": ["AAA", "BBB", "CCC"]})


def at(seconds):
    return (START + pd.Timedelta(seconds=seconds)).isoformat()


@pytest.fixture
def serve(monkeypatch):
    """Answer requests from the given tables. A missing table is a 404, as on the real API."""
    def use(**tables):
        def get(endpoint, **_):
            if endpoint not in tables:
                raise HTTPError(endpoint, 404, "Not found", None, None)
            return tables[endpoint].copy()
        monkeypatch.setattr(openf1, "session_key", lambda *_: 1)
        monkeypatch.setattr(openf1, "get", get)
    return use


def race_tables():
    """Six 100 s laps. AAA changes tyres after lap 3, BBB only passes through the pit lane."""
    laps = pd.DataFrame([
        {"driver_number": car, "lap_number": lap, "date_start": at(100 * (lap - 1)), "lap_duration": 100.0,
         "is_pit_out_lap": lap == 4}
        for car in (1, 2) for lap in range(1, 7)])
    stints = pd.DataFrame(
        [(1, 1, 1, 3, "SOFT", 2), (1, 2, 4, 6, "HARD", 0), (2, 1, 1, 3, "HARD", 0), (2, 2, 4, 6, "HARD", 3)],
        columns=["driver_number", "stint_number", "lap_start", "lap_end", "compound", "tyre_age_at_start"])
    control = pd.DataFrame(
        [(at(510), "YELLOW", "Track", None, "YELLOW FLAG"), (at(520), "CLEAR", "Track", None, "TRACK CLEAR")],
        columns=["date", "flag", "scope", "sector", "message"])
    pit = pd.DataFrame({"driver_number": [1, 2], "lap_number": [3, 3]})
    return {"laps": laps, "stints": stints, "race_control": control, "pit": pit, "drivers": DRIVERS}


def test_race_laps_follow_tyres_stops_and_flags(serve):
    serve(**race_tables())
    laps = openf1.race_laps(2024, "Anywhere")
    assert len(laps) == 12
    a, b = (laps[laps["Driver"] == d].set_index("LapNumber") for d in ("AAA", "BBB"))
    assert a["TyreLife"].tolist() == [3, 4, 5, 1, 2, 3]  # the first set was already two laps old
    assert b["TyreLife"].tolist() == [1, 2, 3, 4, 5, 6]
    assert a["Compound"].tolist() == ["SOFT"] * 3 + ["HARD"] * 3
    assert a["Stint"].tolist() == [1, 1, 1, 2, 2, 2] and set(b["Stint"]) == {1}
    for car in (a, b):
        assert car.index[car["PitIn"]].tolist() == [3] and car.index[car["PitOut"]].tolist() == [4]
        assert car.index[~car["Green"]].tolist() == [6]
    assert a.index[a["NewTyres"]].tolist() == [3] and not b["NewTyres"].any()
    assert a["Time"].diff().dropna().eq(100).all()


def test_race_laps_without_pit_data_use_the_ends_of_stints(serve):
    tables = race_tables()
    del tables["pit"]
    serve(**tables)
    laps = openf1.race_laps(2023, "Anywhere")
    assert laps.loc[laps["PitIn"], ["Driver", "LapNumber"]].values.tolist() == [["AAA", 3]]


def test_race_result_flags_every_kind_of_non_finish(serve):
    serve(drivers=DRIVERS, session_result=pd.DataFrame({
        "driver_number": [2, 1, 3], "position": [1, 2, np.nan], "number_of_laps": [50, 50, 12],
        "dnf": [False, False, True], "dns": [False] * 3, "dsq": [False, True, False]}))
    result = openf1.race_result(2024, "Anywhere").set_index("Driver")
    assert result["Finished"].to_dict() == {"BBB": True, "AAA": False, "CCC": False}
    assert result.loc["BBB", "Position"] == 1 and result.loc["CCC", "Laps"] == 12


def test_qualifying_compares_laps_within_each_segment(serve):
    serve(drivers=DRIVERS,
          starting_grid=pd.DataFrame({"driver_number": [3, 1, 2], "position": [3, 1, 2]}),
          session_result=pd.DataFrame({
              "driver_number": [1, 2, 3],
              # AAA wins the quick last segment. BBB's best is 1% off in the first. CCC never set a real lap.
              "duration": [[100.0, 99.0, 98.0], [101.0, 100.98, None], [110.0, None, None]]}))
    table = openf1.qualifying(2024, "Anywhere")
    assert table["Driver"].tolist() == ["AAA", "BBB", "CCC"] and table["Grid"].tolist() == [1, 2, 3]
    assert table["QualiGap"].tolist() == pytest.approx([0.0, 0.01, np.nan], nan_ok=True)


def test_safety_cars_leave_out_virtual_ones(serve):
    serve(race_control=pd.DataFrame({"message": [
        "SAFETY CAR DEPLOYED", "SAFETY CAR IN THIS LAP", "VIRTUAL SAFETY CAR DEPLOYED", "VSC DEPLOYED", None]}))
    assert openf1.safety_cars(2024, "Anywhere") == 1


def test_unknown_circuit_lists_the_choices(monkeypatch):
    sessions = pd.DataFrame({"circuit_short_name": ["Monza", "Suzuka"], "session_key": [10, 20]})
    monkeypatch.setattr(openf1, "get", lambda *_, **__: sessions)
    assert openf1.session_key(2024, "Suzuka", "Race") == 20
    with pytest.raises(ValueError, match="Monza, Suzuka"):
        openf1.session_key(2024, "Silverstone", "Race")


def test_each_request_is_made_once(monkeypatch, tmp_path):
    asked = []

    def download(url):
        asked.append(url)
        return json.dumps([{"lap_number": 1}]).encode()

    monkeypatch.setattr(openf1, "CACHE", tmp_path)
    monkeypatch.setattr(openf1, "download", download)
    monkeypatch.setattr(openf1.time, "sleep", lambda _: None)
    for _ in range(2):
        assert openf1.get("laps", session_key=7)["lap_number"].tolist() == [1]
    assert asked == ["https://api.openf1.org/v1/laps?session_key=7"]
