"""Download race laps from OpenF1 and save one tidy file.

Usage: python fetch_data.py [--races 2024:Sakhir 2024:Catalunya 2024:Hungaroring]

Races are named by OpenF1's circuit_short_name. Data starts in 2023.
"""

import argparse
import json
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import pandas as pd

DATA = Path(__file__).parent / "data"
API = "https://api.openf1.org/v1"
DEFAULT_RACES = ["2024:Sakhir", "2024:Catalunya", "2024:Hungaroring"]


def get(endpoint: str, **params) -> pd.DataFrame:
    """Fetch one endpoint, keeping a local copy so reruns make no requests."""
    query = urlencode(params)
    cached = DATA / "cache" / f"{endpoint}-{query.replace('&', '-')}.json"
    if not cached.exists():
        with urlopen(f"{API}/{endpoint}?{query}", timeout=60) as response:
            body = response.read()
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(body)
        time.sleep(0.5)  # OpenF1 limits free users to a few requests a second
    return pd.DataFrame(json.loads(cached.read_bytes()))


def seconds(dates: pd.Series) -> pd.Series:
    return (pd.to_datetime(dates, format="ISO8601", utc=True) - pd.Timestamp(0, tz="UTC")).dt.total_seconds()


def caution_periods(messages: pd.DataFrame) -> list[tuple[float, float]]:
    """Start and end times of yellow flags, safety cars and red flags."""
    open_since: dict = {}  # a yellow's sector number, or "track"
    periods = []
    for row in messages.assign(Time=seconds(messages["date"])).sort_values("Time").itertuples():
        text = str(row.message).upper()
        deployed = "SAFETY CAR" in text and "DEPLOYED" in text
        if deployed or row.flag == "RED":
            open_since.setdefault("track", row.Time)
        elif row.flag in ("YELLOW", "DOUBLE YELLOW"):
            open_since.setdefault("track" if row.scope == "Track" else row.sector, row.Time)
        elif row.flag in ("CLEAR", "GREEN") and row.scope == "Track":
            periods += [(start, row.Time) for start in open_since.values()]
            open_since.clear()
        elif row.flag == "CLEAR" and row.sector in open_since:
            periods.append((open_since.pop(row.sector), row.Time))
    return periods + [(start, np.inf) for start in open_since.values()]


def fetch_race(year: int, circuit: str) -> pd.DataFrame:
    sessions = get("sessions", year=year, session_name="Race")
    match = sessions[sessions["circuit_short_name"] == circuit]
    if match.empty:
        options = ", ".join(sessions["circuit_short_name"])
        raise SystemExit(f"No {year} race at {circuit!r}. Choose from: {options}")
    key = int(match["session_key"].iloc[0])

    laps = get("laps", session_key=key)
    stints = get("stints", session_key=key)
    pits = get("pit", session_key=key)
    names = get("drivers", session_key=key).set_index("driver_number")["name_acronym"]

    laps["Start"] = seconds(laps["date_start"])
    laps["Time"] = laps["Start"] + laps["lap_duration"]
    laps = laps.merge(stints[["driver_number", "stint_number", "lap_start", "lap_end",
                              "compound", "tyre_age_at_start"]], on="driver_number")
    laps = laps[laps["lap_number"].between(laps["lap_start"], laps["lap_end"])]
    pit_laps = set(zip(pits["driver_number"], pits["lap_number"]))

    green = pd.Series(True, index=laps.index)
    for start, end in caution_periods(get("race_control", session_key=key)):
        green &= ~((laps["Start"] < end) & (laps["Time"] > start))

    return pd.DataFrame({
        "Race": f"{year} {circuit}",
        "Driver": laps["driver_number"].map(names),
        "LapNumber": laps["lap_number"],
        "Stint": laps["stint_number"],
        "Compound": laps["compound"],
        "TyreLife": laps["tyre_age_at_start"] + laps["lap_number"] - laps["lap_start"] + 1,
        "LapTime": laps["lap_duration"],
        "Time": laps["Time"],
        "PitIn": [pair in pit_laps for pair in zip(laps["driver_number"], laps["lap_number"])],
        "PitOut": laps["is_pit_out_lap"].astype(bool),
        "Green": green,
    })


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--races", nargs="+", default=DEFAULT_RACES, metavar="YEAR:CIRCUIT")
    args = parser.parse_args()

    races = []
    for race in args.races:
        year, circuit = race.split(":", 1)
        races.append(fetch_race(int(year), circuit))
    laps = pd.concat(races, ignore_index=True)
    laps.to_parquet(DATA / "laps.parquet", index=False)
    print(laps.groupby("Race", sort=False).agg(
        Laps=("LapTime", "size"), Drivers=("Driver", "nunique"),
        PitStops=("PitIn", "sum"), GreenShare=("Green", "mean")).to_string())


if __name__ == "__main__":
    main()
