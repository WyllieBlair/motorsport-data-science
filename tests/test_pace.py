"""Checks on a simulated race where every driver's true pace is known."""

import numpy as np
import pandas as pd
import pytest

from racelab.pace import half_race_change, measures, resample, separation
from racelab.tyres import clean_laps

WEAR = {"SOFT": 0.12, "MEDIUM": 0.07, "HARD": 0.03}


def simulate(stops=None):
    """D00 is truly quickest and each later driver is 0.1 s slower, but the
    quickest drivers lose the most time to slow pit stops. Given stops, every
    driver follows them on the same tyres; otherwise each has their own plan."""
    rng = np.random.default_rng(3)
    rows = []
    for d in range(12):
        edges = [0, *(stops or (int(rng.integers(12, 22)), int(rng.integers(32, 44)))), 60]
        order = list(WEAR) if stops else rng.permutation(list(WEAR))
        clock = d * 3.0
        for stint, compound in enumerate(order):
            for lap in range(edges[stint] + 1, edges[stint + 1] + 1):
                age = lap - edges[stint]
                time = 90 + 0.1 * d - 0.05 * lap + WEAR[compound] * age + rng.normal(0, 0.15)
                pit_out, pit_in = stint > 0 and age == 1, stint < 2 and lap == edges[stint + 1]
                time += (60 - 5 * d) * pit_out + 5 * pit_in
                clock += time
                rows.append({
                    "Driver": f"D{d:02}", "LapNumber": lap, "Stint": stint + 1, "Compound": compound,
                    "TyreLife": age, "LapTime": time, "Time": clock,
                    "PitIn": pit_in, "PitOut": pit_out, "Green": True,
                })
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def race():
    return simulate()


def test_adjusted_pace_recovers_true_gaps(race):
    table = measures(race, clean_laps(race))
    true = 0.1 * np.arange(12)
    assert table["AllLaps"].idxmin() != "D00"
    assert table["Adjusted"].to_numpy() == pytest.approx(true, abs=0.1)
    assert (table["Adjusted"] - true).abs().mean() < (table["Clean"] - true).abs().mean()


def test_missing_or_stopped_laps_do_not_flatter_a_driver(race):
    def gap(laps):
        table = measures(laps, clean_laps(laps))["AllLaps"]
        return table["D05"] - table["D04"]

    first, fifth = race["LapNumber"] == 1, race["Driver"] == "D05"
    slow = race.assign(LapTime=race["LapTime"] + 100 * first)
    unrecorded = slow.assign(LapTime=slow["LapTime"].mask(first & fifth))
    red_flag = race.assign(LapTime=race["LapTime"] + 1500 * (first & ~fifth))
    for laps in (unrecorded, slow[~(first & fifth)], red_flag):
        assert gap(laps) == pytest.approx(gap(race), abs=0.05)


def test_early_retirement_has_no_all_laps_average(race):
    retired = race[(race["Driver"] != "D05") | (race["LapNumber"] <= 40)]
    table = measures(retired, clean_laps(retired))
    assert np.isnan(table.loc["D05", "AllLaps"])
    assert table["AllLaps"].notna().sum() == 11 and table["Adjusted"].notna().all()


def test_resampled_gaps_cover_the_truth(race):
    clean = clean_laps(race)
    levels = resample(clean, sorted(clean["Driver"].unique()), runs=100)
    gaps = levels["D11"] - levels["D00"]
    assert gaps.quantile(0.005) < 1.1 < gaps.quantile(0.995)
    assert 0.01 < gaps.std() < 0.2


def test_adjusted_pace_is_steadier_across_halves(race):
    change = half_race_change(clean_laps(race))
    assert change["Adjusted"] < change["Clean"]


def test_separation_spots_a_race_where_everyone_stops_together(race):
    assert separation(clean_laps(race)) > 0.3
    assert separation(clean_laps(simulate(stops=(20, 40)))) < 0.05
