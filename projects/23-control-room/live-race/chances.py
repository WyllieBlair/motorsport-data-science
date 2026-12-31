"""Give the control room the pit stop model's chance that each car stops within three laps.

2023 is predicted from 2024 and 2024 from 2023. Later seasons are left alone, because they are used up
as a test. Writes data/timing/chances-develop.json: {session key: {lap: {driver: chance}}}.

Usage: python chances.py
"""

import json
import sqlite3
import warnings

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


def main() -> None:
    warnings.filterwarnings("ignore", message=".*Maximum iterations.*")
    db = timing.connect()
    found = {}
    for learn, year in (LEARN, LEARN[::-1]):
        found |= chances(*fit(rows(db, learn)), rows(db, year, forecast=True))
    path = timing.EXPORT / "chances-develop.json"
    path.write_text(json.dumps(found), encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
