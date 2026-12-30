"""Checks on simulated races where the value of new tyres is known."""

import numpy as np
import pandas as pd
import pytest

from racelab import openf1
from racelab.undercut import exchanges, fit_model

FRESH = 1.5  # seconds a lap that new tyres are quicker


def race(stops, start, laps=30, slow_lane=None, broken=None, caution=None, penalty=None):
    """Each car laps in 90 s on old tyres. `stops` gives each driver's in lap."""
    rows, lane, served = [], {}, {(d, stops[d]): s for d, s in (penalty or {}).items()}
    for driver, stop in stops.items():
        clock = start[driver]
        for lap in range(1, laps + 1):
            time = 90.0 - FRESH * (lap > stop)
            if lap == stop:
                lane[driver, lap] = 20.0 + (slow_lane or {}).get(driver, 0.0) + (penalty or {}).get(driver, 0.0)
                time += 2.0
            if lap == stop + 1:
                time += lane[driver, stop] + (broken or {}).get(driver, 0.0)
            clock += time
            rows.append({
                "Driver": driver, "LapNumber": lap, "Stint": 1 + (lap > stop),
                "Compound": "HARD" if lap > stop else "MEDIUM", "TyreLife": lap - stop * (lap > stop),
                "LapTime": time, "Time": clock, "PitIn": lap == stop, "NewTyres": lap == stop, "PitOut": lap == stop + 1,
                "Green": lap != caution,
            })
    return pd.DataFrame(rows), pd.Series(lane), pd.Series(served, dtype=float)


def test_gain_is_the_fresh_tyre_advantage_times_the_wait():
    table = exchanges(*race({"AAA": 10, "BBB": 12}, {"AAA": 1.0, "BBB": 0.0}))
    row = table.iloc[0]
    assert len(table) == 1 and row["First"] == "AAA" and row["Undercut"] and row["Worked"]
    assert row["Wait"] == 2 and row["GapBefore"] == pytest.approx(1.0)
    assert row["Gain"] == row["TyreGain"] == pytest.approx(2 * FRESH)


def test_slow_stop_is_not_blamed_on_the_tyres():
    row = exchanges(*race({"AAA": 10, "BBB": 11}, {"AAA": 1.0, "BBB": 0.0}, slow_lane={"AAA": 4})).iloc[0]
    assert not row["Worked"]
    assert row["StopGain"] == pytest.approx(-4)
    assert row["TyreGain"] == pytest.approx(FRESH)


def test_penalty_adds_to_the_gap_to_make_up():
    row = exchanges(*race({"AAA": 10, "BBB": 11}, {"AAA": 1.0, "BBB": 0.0}, penalty={"AAA": 5})).iloc[0]
    assert row["Penalty"] == 5 and row["RivalPenalty"] == 0
    assert row["Needed"] == pytest.approx(6.0) and row["TyreGain"] == pytest.approx(FRESH)


def test_penalties_are_served_at_the_next_stop(monkeypatch):
    call = "FIA STEWARDS: 5 SECOND TIME PENALTY FOR CAR 1 (AAA) - TRACK LIMITS"
    tables = {
        "drivers": pd.DataFrame({"driver_number": [1, 2], "name_acronym": ["AAA", "BBB"]}),
        "pit": pd.DataFrame({"driver_number": [1, 1, 2], "lap_number": [8, 20, 21]}),
        "race_control": pd.DataFrame({
            "date": ["1", "2", "3"], "lap_number": [10, 22, 40],
            "message": [call, call.replace("STEWARDS: ", "STEWARDS: PENALTY SERVED - "), call]}),
    }
    monkeypatch.setattr(openf1, "session_key", lambda *_: 1)
    monkeypatch.setattr(openf1, "get", lambda endpoint, **_: tables[endpoint])
    assert openf1.penalties_served(2025, "Anywhere").to_dict() == {("AAA", 20): 5}


def test_car_ahead_stopping_first_is_not_an_undercut():
    row = exchanges(*race({"AAA": 10, "BBB": 11}, {"AAA": 0.0, "BBB": 1.0})).iloc[0]
    assert row["First"] == "AAA" and not row["Undercut"] and not row["Worked"]
    assert row["TyreGain"] == pytest.approx(FRESH)


def test_unfair_comparisons_are_left_out():
    stops, start = {"AAA": 10, "BBB": 11, "CCC": 20, "DDD": 25}, {"AAA": 1.0, "BBB": 0.0, "CCC": 50, "DDD": 90}
    assert len(exchanges(*race(stops, start))) == 1
    assert exchanges(*race(stops, start, caution=11)).empty
    assert exchanges(*race(stops, start, broken={"BBB": 30})).empty  # damage, not strategy
    assert exchanges(*race({"AAA": 10, "BBB": 11}, {"AAA": 9.0, "BBB": 0.0})).empty  # too far apart


def test_model_recovers_the_gain_and_its_chances_match():
    rng = np.random.default_rng(1)
    wait, gap = rng.integers(1, 6, 3000), rng.uniform(-3.5, 3.5, 3000)
    tyre = 0.2 + 1.3 * wait + rng.normal(0, 1, 3000)
    gain = tyre + rng.normal(0, 1, 3000)
    table = pd.DataFrame({"Wait": wait, "TyreGain": tyre, "Gain": gain, "GapBefore": gap,
                          "Undercut": gap > 0, "Penalty": 0, "RivalPenalty": 0, "Worked": (gap > 0) & (gain > gap)})
    model = fit_model(table)
    assert model.per_lap == pytest.approx(1.3, abs=0.1)
    assert model.chance(model.tyre_gain(1), 1) == pytest.approx(0.5, abs=0.06)
    assert model.chance(0.5, 1) > model.chance(2.5, 1)
    assert model.chance(1.0, 1) < model.chance(1.0) < model.chance(1.0, 5)  # not knowing sits in between
