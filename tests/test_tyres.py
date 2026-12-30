"""Checks on simulated races, where the true degradation is known."""

import numpy as np
import pandas as pd
import pytest

from racelab.openf1 import caution_periods, join_stints, without_new_tyres
from racelab.tyres import (
    DROP_LAPS, clean_laps, degradation, drop_rate, fit, fit_races, late_drop, pool, stint_table,
    typical_life, validate,
)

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
        (400, None, None, None, "RED FLAG - RACE SUSPENDED"),  # as worded from 2026
        (900, "GREEN", "Track", None, "GREEN LIGHT - PIT EXIT OPEN"),
    ]
    messages = pd.DataFrame(rows, columns=["date", "flag", "scope", "sector", "message"])
    messages["date"] = [(base + pd.Timedelta(seconds=s)).isoformat() for s in messages["date"]]
    start = base.timestamp()
    periods = [(a - start, b - start) for a, b in caution_periods(messages)]
    assert periods == [(0, 20), (100, 260), (300, 340), (400, 900)]


def test_a_trip_through_the_pit_lane_on_the_same_tyres_is_not_a_new_stint():
    stints = pd.DataFrame(
        [(1, 1, 1, 9, "HARD", 0), (1, 2, 10, 20, "HARD", 9), (1, 3, 21, 30, "HARD", 0), (2, 1, 1, 9, "HARD", 0),
         (2, 2, 10, 30, "SOFT", 9)],
        columns=["driver_number", "stint_number", "lap_start", "lap_end", "compound", "tyre_age_at_start"])
    assert join_stints(stints)["stint_number"].tolist() == [1, 1, 2, 1, 2]
    assert without_new_tyres(stints, {(1, 9), (1, 20), (2, 9)}) == {(1, 9)}
    # Garages past the finish line: the visit is recorded a lap after the stint ends.
    assert without_new_tyres(stints, {(1, 10), (1, 21), (2, 10)}) == {(1, 10)}
    assert without_new_tyres(stints, {(1, 15)}) == set()  # no stint recorded


def test_a_race_that_cannot_separate_wear_from_fuel_does_no_harm(race):
    # Everyone stops on the same lap for the same tyre, as after an early safety car.
    flat = race[race["Stint"] == 1].assign(Race="B", Compound="HARD")
    laps = pd.concat([clean_laps(race.assign(Race="A")), clean_laps(flat)], ignore_index=True)
    params = fit_races(laps).params
    for compound, true in TRUE.items():
        assert params[f"C(Compound)[{compound}]:TyreLife"] == pytest.approx(true, abs=0.01)


def test_typical_life_counts_unfinished_stints_as_survivors():
    ages = pd.Series([10, 20, 30, 40])
    assert typical_life(ages, pd.Series([True] * 4)) == 20
    # The tyre taken off at 10 might have lasted, so the median moves later.
    assert typical_life(ages, pd.Series([False, True, True, True])) == 30
    assert typical_life(ages, pd.Series([False] * 4)) == np.inf


def test_late_drop_is_measured_before_a_stop(race):
    race = race.assign(Race="A")
    assert drop_rate(late_drop(clean_laps(race), stint_table(race))) < 0.02
    into = DROP_LAPS + 1 - (race.groupby(["Driver", "Stint"])["LapNumber"].transform("max") - race["LapNumber"])
    dropping = race.assign(LapTime=race["LapTime"] + 0.1 * into.clip(lower=0) * (race["Stint"] < 3))
    assert drop_rate(late_drop(clean_laps(dropping), stint_table(dropping))) == pytest.approx(0.1, abs=0.02)


def test_pooling_recovers_the_mean_and_the_real_spread():
    rng = np.random.default_rng(0)
    errors = rng.uniform(0.005, 0.02, 400)
    result = pool(rng.normal(0.08, 0.03, 400) + rng.normal(0, errors), errors)
    assert result["Mean"] == pytest.approx(0.08, abs=0.005)
    assert result["Between"] == pytest.approx(0.03, abs=0.004)
    assert result["Low"] < 0.08 < result["High"]


def test_pooling_favours_precise_races_when_races_agree():
    assert pool([0.05, 0.10], [0.01, 0.10])["Mean"] == pytest.approx(0.0505, abs=0.0005)
