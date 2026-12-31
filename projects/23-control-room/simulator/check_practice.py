"""Do practice long runs improve race pace predicted from qualifying and form?

For each season, how much weight practice deserves is chosen on earlier seasons
only. Writes results/practice.csv. The first run downloads every practice
session since 2023, which takes about 20 minutes.
"""

import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.error import HTTPError

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from pace_history import calendar, pace_history

from racelab import openf1
from racelab.form import centred, fit_form, predict
from racelab.tyres import DRY

YEARS = [2023, 2024, 2025, 2026]
MIN_RUN = 5  # laps
RACE_PACE = (1.02, 1.10)  # long runs are this many times the session's best lap
STEADY = 0.015  # laps further than this from the run's median are dropped
MIN_DRIVERS = 8
LARGEST_GAP = 0.03  # a gap to the field this big says more about fuel than pace


def long_runs(session: int) -> pd.DataFrame | None:
    """Race-like laps from one practice session."""
    try:
        laps, stints, drivers = (openf1.get(e, session_key=session) for e in ("laps", "stints", "drivers"))
    except HTTPError as error:
        if error.code != 404:
            raise
        return None  # cancelled, or no timing
    laps = laps.merge(stints[["driver_number", "stint_number", "lap_start", "lap_end", "compound",
                              "tyre_age_at_start"]], on="driver_number")
    laps = laps[laps["lap_number"].between(laps["lap_start"], laps["lap_end"]) & laps["compound"].isin(DRY)
                & ~laps["is_pit_out_lap"].astype(bool)].dropna(subset=["lap_duration"])
    best = laps["lap_duration"].min()
    laps = laps[laps["lap_duration"].between(RACE_PACE[0] * best, RACE_PACE[1] * best)]
    run = [laps["driver_number"], laps["stint_number"]]
    median = laps.groupby(run)["lap_duration"].transform("median")
    laps = laps[(laps["lap_duration"] / median - 1).abs() < STEADY]
    run = [laps["driver_number"], laps["stint_number"]]
    laps = laps[laps.groupby(run)["lap_duration"].transform("size") >= MIN_RUN]
    return pd.DataFrame({
        "Driver": laps["driver_number"].map(drivers.set_index("driver_number")["name_acronym"]),
        "Session": session, "Compound": laps["compound"], "Pace": laps["lap_duration"] / best,
        "Age": laps["tyre_age_at_start"] + laps["lap_number"] - laps["lap_start"] + 1})


def practice_pace(job: tuple[int, int, str]) -> pd.DataFrame | None:
    """Each driver's long-run pace, comparing them on the same session, tyre and tyre age."""
    year, number, circuit = job
    race = openf1.get("sessions", year=year, session_name="Race")
    meeting = race.loc[race["circuit_short_name"] == circuit, "meeting_key"].iloc[0]
    found = []
    for i in (1, 2, 3):
        sessions = openf1.get("sessions", year=year, session_name=f"Practice {i}")
        found += [long_runs(int(k)) for k in sessions.loc[sessions["meeting_key"] == meeting, "session_key"]]
    found = [f for f in found if f is not None]
    if not found or (laps := pd.concat(found))["Driver"].nunique() < MIN_DRIVERS:
        return None
    with warnings.catch_warnings():  # small weekends can leave a compound tied to a session
        warnings.simplefilter("ignore")
        params = smf.ols("Pace ~ C(Driver) + C(Session) + C(Compound) + Age", data=laps).fit().params
    drivers = sorted(laps["Driver"].unique())
    levels = [params.get(f"C(Driver)[T.{d}]", 0.0) for d in drivers]
    return pd.DataFrame({"Year": year, "Round": number, "Driver": drivers, "Practice": levels - np.median(levels)})


def main() -> None:
    jobs = [(year, i, c) for year in YEARS for i, c in enumerate(calendar(year), 1)]
    with ProcessPoolExecutor() as pool:
        history = pace_history(YEARS, pool)
        practice = pd.concat([p for p in pool.map(practice_pace, jobs) if p is not None])
    history = history.merge(practice, on=["Year", "Round", "Driver"], how="left")
    history["Practice"] = centred(history["Practice"].clip(-LARGEST_GAP, LARGEST_GAP), history)

    rows = []
    for year in YEARS[1:]:
        past = history[history["Year"] < year].reset_index(drop=True)
        season = history[history["Year"] == year].reset_index(drop=True)
        model = fit_form(past)
        past, season = (t.assign(Form=predict(t, model)).dropna(subset=["RacePace", "Form", "Practice"])
                        for t in (past, season))

        def error(table: pd.DataFrame, weight: float) -> float:
            guess = (1 - weight) * table["Form"] + weight * table["Practice"]
            return 100 * float((guess - table["RacePace"]).abs().mean())

        weight = min(np.linspace(0, 1, 21).round(2), key=lambda w: error(past, w))
        rows.append({"Season": year, "Races": season["Round"].nunique(), "Weight": weight,
                     "Form": error(season, 0), "Form and practice": error(season, weight),
                     "Practice only": error(season, 1)})
    table = pd.DataFrame(rows).round(3)
    table.to_csv(Path(__file__).parent / "results" / "practice.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
