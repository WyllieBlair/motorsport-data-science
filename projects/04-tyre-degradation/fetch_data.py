"""Download race laps with FastF1 and save one tidy file.

Usage: python fetch_data.py [--races 2024:Bahrain 2024:Spain 2024:Hungary]
"""

import argparse
from pathlib import Path

import fastf1
import pandas as pd

DATA = Path(__file__).parent / "data"
DEFAULT_RACES = ["2024:Bahrain", "2024:Spain", "2024:Hungary"]
COLUMNS = [
    "Driver", "Team", "LapNumber", "Stint", "Compound", "TyreLife", "FreshTyre",
    "LapTime", "Time", "PitInTime", "PitOutTime", "TrackStatus", "IsAccurate",
]


def fetch_race(year: int, name: str) -> pd.DataFrame:
    session = fastf1.get_session(year, name, "R")
    session.load(laps=True, telemetry=False, weather=False, messages=True)
    laps = pd.DataFrame(session.laps)[COLUMNS].copy()
    for col in ["LapTime", "Time", "PitInTime", "PitOutTime"]:
        laps[col] = laps[col].dt.total_seconds()
    laps.insert(0, "Race", f"{year} {name}")
    return laps


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--races", nargs="+", default=DEFAULT_RACES, metavar="YEAR:NAME")
    args = parser.parse_args()

    cache = DATA / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    fastf1.Cache.enable_cache(str(cache))

    races = []
    for race in args.races:
        year, name = race.split(":", 1)
        races.append(fetch_race(int(year), name))
    laps = pd.concat(races, ignore_index=True)
    laps.to_parquet(DATA / "laps.parquet", index=False)
    print(laps.groupby("Race").size().to_string())


if __name__ == "__main__":
    main()
