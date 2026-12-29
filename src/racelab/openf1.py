"""Race data from the OpenF1 API, tidied and cached in data/cache.

Races are named by OpenF1's circuit_short_name. Data starts in 2023.
"""

import json
import re
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import pandas as pd

CACHE = Path(__file__).parents[2] / "data" / "cache"
API = "https://api.openf1.org/v1"
RETRIES = 5
ABORTED_LAP = 0.03  # a best qualifying lap this far off was not a real attempt


def download(url: str) -> bytes:
    for attempt in range(RETRIES):
        try:
            with urlopen(url, timeout=60) as response:
                return response.read()
        except HTTPError as error:
            if error.code != 429 or attempt == RETRIES - 1:
                raise
            time.sleep(15)  # over the free limit: wait for it to reset
    raise AssertionError("unreachable")


def cache_path(endpoint: str, **params) -> Path:
    return CACHE / f"{endpoint}-{urlencode(params).replace('&', '-')}.json"


def get(endpoint: str, **params) -> pd.DataFrame:
    """Fetch one endpoint, keeping a local copy so reruns make no requests."""
    cached = cache_path(endpoint, **params)
    if not cached.exists():
        body = download(f"{API}/{endpoint}?{urlencode(params)}")
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(body)
        time.sleep(0.5)
    return pd.DataFrame(json.loads(cached.read_bytes()))


def seconds(dates: pd.Series) -> pd.Series:
    return (pd.to_datetime(dates, format="ISO8601", utc=True) - pd.Timestamp(0, tz="UTC")).dt.total_seconds()


def caution_periods(messages: pd.DataFrame) -> list[tuple[float, float]]:
    """Start and end times of yellow flags, safety cars and red flags."""
    open_since: dict = {}  # a yellow's sector number, or "track"
    periods = []
    for row in messages.assign(Time=seconds(messages["date"])).sort_values("Time").itertuples():
        text = str(row.message).upper()
        deployed = ("SAFETY CAR" in text or "VSC" in text) and "DEPLOYED" in text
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


def session_key(year: int, circuit: str, name: str) -> int:
    sessions = get("sessions", year=year, session_name=name)
    match = sessions[sessions["circuit_short_name"] == circuit]
    if match.empty:
        options = ", ".join(sessions["circuit_short_name"])
        raise ValueError(f"No {year} {name} at {circuit!r}. Choose from: {options}")
    return int(match["session_key"].iloc[0])


def race_laps(year: int, circuit: str) -> pd.DataFrame:
    """One row per driver per lap."""
    key = session_key(year, circuit, "Race")
    laps = get("laps", session_key=key)
    stints = get("stints", session_key=key)
    names = get("drivers", session_key=key).set_index("driver_number")["name_acronym"]

    laps["Start"] = seconds(laps["date_start"])
    laps["Time"] = laps["Start"] + laps["lap_duration"]
    laps = laps.merge(stints[["driver_number", "stint_number", "lap_start", "lap_end",
                              "compound", "tyre_age_at_start"]], on="driver_number")
    laps = laps[laps["lap_number"].between(laps["lap_start"], laps["lap_end"])]
    try:
        pits = get("pit", session_key=key)
        pit_laps = set(zip(pits["driver_number"], pits["lap_number"]))
    except HTTPError as error:
        if error.code != 404:
            raise
        # Two early 2023 races have no pit data: use the last lap of each stint but the final one.
        last = stints.groupby("driver_number")["stint_number"].transform("max")
        ended = stints[stints["stint_number"] < last]
        pit_laps = set(zip(ended["driver_number"], ended["lap_end"]))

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


def safety_cars(year: int, circuit: str) -> int:
    """How many times the full safety car was deployed."""
    messages = get("race_control", session_key=session_key(year, circuit, "Race"))["message"]
    text = messages.astype(str).str.upper()
    return int((text.str.contains("SAFETY CAR DEPLOYED") & ~text.str.contains("VIRTUAL")).sum())


def race_result(year: int, circuit: str) -> pd.DataFrame:
    """Finishing order, with drivers who did not finish flagged."""
    key = session_key(year, circuit, "Race")
    names = get("drivers", session_key=key).set_index("driver_number")["name_acronym"]
    result = get("session_result", session_key=key)
    return pd.DataFrame({
        "Driver": result["driver_number"].map(names),
        "Position": result["position"],
        "Laps": result["number_of_laps"],
        "Finished": ~(result["dnf"] | result["dns"] | result["dsq"]).astype(bool),
    })


def qualifying(year: int, circuit: str) -> pd.DataFrame:
    """Grid position, and qualifying pace as a fraction slower than the best.

    Tracks speed up through qualifying, so each lap is compared with the best
    lap of the same segment, and a driver keeps their best comparison. Drivers
    without a representative lap get no pace.
    """
    key = session_key(year, circuit, "Qualifying")
    names = get("drivers", session_key=key).set_index("driver_number")["name_acronym"]
    grid = get("starting_grid", session_key=key).set_index("driver_number")["position"]
    result = get("session_result", session_key=key).set_index("driver_number")
    segments = pd.DataFrame(
        [[np.nan if t is None else t for t in times] if isinstance(times, list) else [np.nan] * 3
         for times in result["duration"]],
        index=result.index, dtype=float,
    )
    gap = (segments / segments.min() - 1).min(axis=1)
    gap = gap.where(gap < ABORTED_LAP)
    table = pd.DataFrame({"Grid": grid, "QualiGap": gap})
    table.insert(0, "Driver", table.index.map(names))
    return table.sort_values("Grid").reset_index(drop=True)


def pit_lane_times(year: int, circuit: str) -> pd.Series:
    """Seconds from pit entry to pit exit, by driver and lap. Empty without pit data."""
    key = session_key(year, circuit, "Race")
    names = get("drivers", session_key=key).set_index("driver_number")["name_acronym"]
    try:
        pits = get("pit", session_key=key)
    except HTTPError as error:
        if error.code != 404:
            raise
        return pd.Series(dtype=float)
    pits["Driver"] = pits["driver_number"].map(names)
    return pits.drop_duplicates(["Driver", "lap_number"]).set_index(["Driver", "lap_number"])["lane_duration"]


def track_temperature(year: int, circuit: str) -> float:
    """Average track temperature during the race, in degrees Celsius."""
    weather = get("weather", session_key=session_key(year, circuit, "Race"))
    laps, time = race_laps(year, circuit), seconds(weather["date"])
    return float(weather.loc[time.between(laps["Time"].min(), laps["Time"].max()), "track_temperature"].mean())


def penalties_served(year: int, circuit: str) -> pd.Series:
    """Seconds of time penalty served at each stop, by driver and lap.

    A time penalty is served at the driver's next stop after it is announced.
    Penalties with no later stop are added to the race time, so they are left out.
    """
    key = session_key(year, circuit, "Race")
    names = get("drivers", session_key=key).set_index("driver_number")["name_acronym"]
    messages, stops = get("race_control", session_key=key), get("pit", session_key=key)
    served: dict[tuple[str, int], int] = {}
    if stops.empty:
        return pd.Series(served, dtype=float)
    for message in messages.sort_values("date").itertuples():
        text = str(message.message).upper()
        found = re.search(r"(\d+) SECOND TIME PENALTY FOR CAR (\d+)", text)
        if not found or "PENALTY SERVED" in text:
            continue
        length, car = map(int, found.groups())
        later = stops.loc[(stops["driver_number"] == car) & (stops["lap_number"] >= message.lap_number), "lap_number"]
        if len(later) and car in names.index:
            stop = (names[car], int(later.min()))
            served[stop] = served.get(stop, 0) + length
    return pd.Series(served, dtype=float)
