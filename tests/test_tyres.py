"""Checks on simulated races, where the true degradation is known."""

import numpy as np
import pandas as pd
import pytest

from racelab.openf1 import caution_periods
from racelab.tyres import clean_laps, degradation, fit, validate

TRUE = {"SOFT": 0.12, "MEDIUM": 0.07, "HARD": 0.03}
FUEL = -0.05


@pytest.fixture
def race():
    rng = np.random.default_rng(1)
    rows = []
    for d in range(20):
        stops = [0, int(rng.integers(12, 22)), int(rng.integers(32, 44)), 60]
        order = rng.permutation(list(TRUE))
        clock = d * 3.0
        for stint in range(3):
            for lap in range(stops[stint] + 1, stops[stint + 1] + 1):
                age = lap - stops[stint]
                time = 90 + 0.1 * d + FUEL * lap + TRUE[order[stint]] * age + rng.normal(0, 0.15)
                pit_out = stint > 0 and age == 1
                pit_in = stint < 2 and lap == stops[stint + 1]
                time += 15 * pit_out + 5 * pit_in
                clock += time
                rows.append({
                    "Driver": f"D{d:02}", "LapNumber": lap, "Stint": stint + 1,
                    "Compound": order[stint], "TyreLife": age, "LapTime": time, "Time": clock,
                    "PitIn": pit_in, "PitOut": pit_out, "Green": lap not in (25, 26),
                })
    return pd.DataFrame(rows)


def test_cleaning_removes_unrepresentative_laps(race):
    clean = clean_laps(race)
    assert clean["LapNumber"].min() > 1
    assert not clean["PitIn"].any() and not clean["PitOut"].any()
    assert not clean["LapNumber"].isin([25, 26]).any()


def test_model_separates_tyre_wear_from_fuel(race):
    clean = clean_laps(race)
    result = fit(clean)
    table = degradation(result, clean).set_index("Compound")
    for compound, true in TRUE.items():
        assert table.loc[compound, "SecPerLap"] == pytest.approx(true, abs=0.01)
    assert result.params["LapNumber"] == pytest.approx(FUEL, abs=0.005)


def test_model_beats_baselines_on_unseen_drivers(race):
    mae = validate(clean_laps(race)).drop(columns=["StintId", "LapNumber"]).abs().mean()
    assert mae["Model"] < mae["Shared trend"] < mae["No change"]


def test_caution_periods_close_on_the_matching_clear():
    base = pd.Timestamp("2024-01-01T12:00:00Z")
    rows = [
        (0, "YELLOW", "Sector", 4, "YELLOW IN TRACK SECTOR 4"),
        (10, "CLEAR", "Sector", 7, "CLEAR IN TRACK SECTOR 7"),
        (20, "CLEAR", "Sector", 4, "CLEAR IN TRACK SECTOR 4"),
        (100, None, None, None, "SAFETY CAR DEPLOYED"),
        (200, None, None, None, "SAFETY CAR IN THIS LAP"),
        (260, "CLEAR", "Track", None, "TRACK CLEAR"),
        (300, None, None, None, "VSC DEPLOYED"),
        (340, "GREEN", "Track", None, "GREEN LIGHT"),
    ]
    messages = pd.DataFrame(rows, columns=["date", "flag", "scope", "sector", "message"])
    messages["date"] = [(base + pd.Timedelta(seconds=s)).isoformat() for s in messages["date"]]
    start = base.timestamp()
    periods = [(a - start, b - start) for a, b in caution_periods(messages)]
    assert periods == [(0, 20), (100, 260), (300, 340)]
