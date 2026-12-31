"""Qualifying and race pace of every driver, race by race, for the form model."""

from functools import cache

import numpy as np
import pandas as pd

from racelab import openf1
from racelab.pace import MIN_LAPS, MIN_SEPARATION, driver_levels, separation
from racelab.tyres import clean_laps, fit

NO_TIMING = {(2023, "Imola"), (2026, "Sakhir"), (2026, "Jeddah")}
MAX_WET = 0.05  # share of laps on wet-weather tyres


def calendar(year: int) -> list[str]:
    sessions = openf1.get("sessions", year=year, session_name="Race").sort_values("date_start")
    if "is_cancelled" in sessions:
        sessions = sessions[~sessions["is_cancelled"].eq(True)]
    return [c for c in sessions["circuit_short_name"] if (year, c) not in NO_TIMING]


@cache
def is_dry(year: int, circuit: str) -> bool:
    compounds = openf1.race_laps(year, circuit)["Compound"]
    return bool(compounds.isin(["INTERMEDIATE", "WET"]).mean() <= MAX_WET)


@cache
def measurable(year: int, circuit: str) -> bool:
    """Dry, with fuel burn and tyre wear separable, so pace and wear mean something."""
    if not is_dry(year, circuit):
        return False
    clean = clean_laps(openf1.race_laps(year, circuit))
    return not clean.empty and separation(clean) >= MIN_SEPARATION


def race_rows(job: tuple[int, int, str]) -> pd.DataFrame:
    """One race. Race pace is missing where the race could not be measured."""
    year, number, circuit = job
    table = openf1.qualifying(year, circuit)[["Driver", "QualiGap"]].rename(columns={"QualiGap": "QualiPace"})
    table["RacePace"] = np.nan
    if measurable(year, circuit):
        clean = clean_laps(openf1.race_laps(year, circuit))
        laps = clean["Driver"].value_counts()
        levels = driver_levels(fit(clean).params, laps[laps >= MIN_LAPS].index) / clean["LapTime"].median()
        table["RacePace"] = table["Driver"].map(levels - levels.mean())
    return table.assign(Year=year, Round=number, Circuit=circuit)


def pace_history(years, pool) -> pd.DataFrame:
    jobs = [(year, i, c) for year in years for i, c in enumerate(calendar(year), 1)]
    return pd.concat(pool.map(race_rows, jobs), ignore_index=True)
