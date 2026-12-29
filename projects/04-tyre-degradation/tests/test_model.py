"""Checks on simulated races, where the true degradation is known."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
from model import clean_laps, degradation, fit, validate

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
                    "PitInTime": clock if pit_in else np.nan,
                    "PitOutTime": clock if pit_out else np.nan,
                    "TrackStatus": "4" if lap in (25, 26) else "1", "IsAccurate": True,
                })
    return pd.DataFrame(rows)


def test_cleaning_removes_unrepresentative_laps(race):
    clean = clean_laps(race)
    assert clean["LapNumber"].min() > 1
    assert clean["PitInTime"].isna().all() and clean["PitOutTime"].isna().all()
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
