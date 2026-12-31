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


def red_flags(messages: pd.DataFrame) -> pd.Series:
    """Which messages stop the session. From 2026 only the text says so, not the flag column."""
    return messages["flag"].eq("RED") | messages["message"].astype(str).str.upper().str.startswith("RED FLAG")


def join_stints(stints: pd.DataFrame) -> pd.DataFrame:
    """Join stints that carry on with the same tyres, so each new stint means new tyres.

    OpenF1 starts a stint whenever a car passes through the pit lane, even when
    the whole field is sent through it behind a safety car.
    """
    stints = stints.sort_values(["driver_number", "stint_number"])
    # Lap number and tyre age rise together, so this only changes with the tyres.
    fitted = stints["lap_start"] - stints["tyre_age_at_start"]
    before = stints.assign(Fitted=fitted).groupby("driver_number")[["compound", "Fitted"]].shift()
    changed = (stints["compound"] != before["compound"]) | (fitted != before["Fitted"])
    return stints.assign(stint_number=changed.groupby(stints["driver_number"]).cumsum())


def without_new_tyres(stints: pd.DataFrame, pit_laps: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """The trips into the pit lane, by car and lap, where the tyres stayed on.

    Where the garages are past the finish line, OpenF1 starts the new stint a lap
    before the pit visit, so the usual difference in each race is found first. A
    visit with no matching stint counts as a stop, because some stints are missing.
    """
    joined = join_stints(stints)
    following = joined.groupby("driver_number")["stint_number"].shift(-1)
    kept = {(car, lap): number == after for car, lap, number, after in
            zip(joined["driver_number"], joined["lap_end"], joined["stint_number"], following) if pd.notna(after)}
    usual = max((0, -1, 1), key=lambda k: sum((car, lap + k) in kept for car, lap in pit_laps))
    order = sorted((0, -1, 1), key=lambda k: k != usual)
    return {(car, lap) for car, lap in pit_laps
            if next((kept[car, lap + k] for k in order if (car, lap + k) in kept), False)}


def caution_periods(messages: pd.DataFrame) -> list[tuple[float, float]]:
    """Start and end times of yellow flags, safety cars and red flags."""
    open_since: dict = {}  # a yellow's sector number, or "track"
    periods = []
    timed = messages.assign(Time=seconds(messages["date"]), Red=red_flags(messages))
    for row in timed.sort_values("Time").itertuples():
        text = str(row.message).upper()
        deployed = ("SAFETY CAR" in text or "VSC" in text) and "DEPLOYED" in text
        if deployed or row.Red:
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
    """One row per driver per lap.

    `PitIn` marks laps that end in the pit lane. `NewTyres` leaves out those where the
    car is known to have kept its tyres, such as for a penalty.
    """
    key = session_key(year, circuit, "Race")
    try:
        pits = get("pit", session_key=key)
    except HTTPError as error:
        if error.code != 404:
            raise
        pits = None
    return tidy_laps(f"{year} {circuit}", get("laps", session_key=key), get("stints", session_key=key),
                     get("drivers", session_key=key), pits, get("race_control", session_key=key))


def tidy_laps(race: str, laps: pd.DataFrame, recorded: pd.DataFrame, drivers: pd.DataFrame,
              pits: pd.DataFrame | None, messages: pd.DataFrame) -> pd.DataFrame:
    """The table `race_laps` returns, from OpenF1's own tables. `pits` is None if there is no pit data."""
    stints = join_stints(recorded)
    names = drivers.set_index("driver_number")["name_acronym"]

    laps = laps.assign(Start=seconds(laps["date_start"]))
    laps["Time"] = laps["Start"] + laps["lap_duration"]
    laps = laps.merge(stints[["driver_number", "stint_number", "lap_start", "lap_end",
                              "compound", "tyre_age_at_start"]], on="driver_number")
    laps = laps[laps["lap_number"].between(laps["lap_start"], laps["lap_end"])]
    laps = laps.drop_duplicates(["driver_number", "lap_number", "stint_number"])
    if pits is not None:
        pit_laps = set(zip(pits["driver_number"], pits["lap_number"]))
    else:
        # Six early 2023 races have no pit data: use the last lap of each stint but the final one.
        last = stints.groupby("driver_number")["stint_number"].transform("max")
        ended = stints[stints["stint_number"] < last]
        pit_laps = set(zip(ended["driver_number"], ended["lap_end"]))

    changes = pit_laps - without_new_tyres(recorded, pit_laps)

    green = pd.Series(True, index=laps.index)
    for start, end in caution_periods(messages):
        green &= ~((laps["Start"] < end) & (laps["Time"] > start))

    return pd.DataFrame({
        "Race": race,
        "Driver": laps["driver_number"].map(names),
        "LapNumber": laps["lap_number"],
        "Stint": laps["stint_number"],
        "Compound": laps["compound"],
        "TyreLife": laps["tyre_age_at_start"] + laps["lap_number"] - laps["lap_start"] + 1,
        "LapTime": laps["lap_duration"],
        "Time": laps["Time"],
        "PitIn": [pair in pit_laps for pair in zip(laps["driver_number"], laps["lap_number"])],
        "NewTyres": [pair in changes for pair in zip(laps["driver_number"], laps["lap_number"])],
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
