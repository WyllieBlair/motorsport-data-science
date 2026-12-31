"""Give the control room the pit stop model's chance that each car stops within three laps.

Writes data/timing/chances-<name>.json: {session key: {lap: {driver: chance}}}.

Usage: python chances.py            # 2023 from 2024 and 2024 from 2023, to develop on
       python chances.py --later    # 2025 and 2026 from 2023 and 2024
"""

import argparse
import json
import sqlite3
import warnings
from pathlib import Path

import pandas as pd

from racelab import timing
from racelab.stops import WET_SHARE, Model, add_age_share, methods, race_rows, track_periods, usual_stints, wet_share

LEARN = (2023, 2024)


def race_rows_of(db: sqlite3.Connection, key: int, forecast: bool = False) -> pd.DataFrame:
    laps, race = timing.race_laps(db, key), timing.openf1_tables(db, key)
    if wet_share(laps) > WET_SHARE:
        return pd.DataFrame()
    teams = dict(zip(race["drivers"]["name_acronym"], race["drivers"]["team_name"]))
    return race_rows(laps, track_periods(race["messages"]), teams, forecast).assign(Key=key)


def rows(db: sqlite3.Connection, year: int, forecast: bool = False) -> pd.DataFrame:
    """Every dry race of a season that is not on hold, with one row per car per lap."""
    return pd.concat([race_rows_of(db, key, forecast) for key, _ in timing.ready(db, year)], ignore_index=True)


def fit(past: pd.DataFrame) -> tuple[Model, pd.Series]:
    usual = usual_stints(past)
    return methods()["Machine learning"].fit(add_age_share(past, usual), past["Stop"]), usual


def by_lap(race: pd.DataFrame) -> dict:
    return {int(lap): dict(zip(cars["Driver"], cars["Chance"])) for lap, cars in race.groupby("Lap")}


def chances(model: Model, usual: pd.Series, later: pd.DataFrame) -> dict:
    later = later.assign(Chance=model.predict_proba(add_age_share(later, usual))[:, 1].round(4))
    return {int(key): by_lap(race) for key, race in later.groupby("Key")}


def save(name: str, found: dict) -> Path:
    path = timing.EXPORT / f"chances-{name}.json"
    path.write_text(json.dumps(found), encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--later", action="store_true", help="2025 and 2026, which are already used up as a test")
    options = parser.parse_args()
    warnings.filterwarnings("ignore", message=".*Maximum iterations.*")
    db = timing.connect()
    past = {year: rows(db, year) for year in LEARN}
    if options.later:
        model, usual = fit(pd.concat(past.values(), ignore_index=True))
        found = {}
        for year in (2025, 2026):
            found |= chances(model, usual, rows(db, year, forecast=True))
        print(save("later", found))
        return
    found = {}
    for learn, year in (LEARN, LEARN[::-1]):
        found |= chances(*fit(past[learn]), rows(db, year, forecast=True))
    print(save("develop", found))


if __name__ == "__main__":
    main()
