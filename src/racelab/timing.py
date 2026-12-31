"""One checked store of OpenF1 timing, in data/timing.sqlite.

Each session is loaded whole or not at all. An answer that has not changed since the
last load is skipped, and one that has replaces the session. Every session is then
checked, and what the checks find is kept beside the data in the `faults` table.

Usage: python -m racelab.timing [--year 2027] [--export]
"""

import argparse
import hashlib
import json
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode

import pandas as pd

from racelab import openf1, telemetry

PATH = openf1.CACHE.parent / "timing.sqlite"
EXPORT = openf1.CACHE.parent / "timing"
SCHEMA = Path(__file__).with_name("timing.sql")
YEARS = (2023, 2024, 2025, 2026)
ENDPOINTS = {"Race": ("drivers", "laps", "stints", "pit", "race_control"), "Qualifying": ("drivers", "laps")}
SPACING = 2.1  # seconds between requests: the free limit is 30 a minute
SETTLE = 7 * 86400  # OpenF1 can correct a session in its first days, so it is asked for again until then
WAIT = 2 * 3600  # seconds after the planned end before a session is loaded

HOLD_MISSING = 0.1  # with more than this share of its laps missing, a race is kept out of forecasts
SLOWING = 2  # laps at the end that can have no time: the one a car retires on, or the lap after the flag
CLOCK = 1.0  # seconds a lap's end may differ from the start of the next

Fetch = Callable[..., bytes | None]


class NoData(Exception):
    """The source has nothing for a session it had data for before, or nothing at all yet."""


def connect(path: Path | str = PATH) -> sqlite3.Connection:
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA.read_text(encoding="utf-8"))
    return db


def fetch(endpoint: str, fresh: bool = False, **params) -> bytes | None:
    """One answer from OpenF1 or the local copy. None means OpenF1 has no data there."""
    path = openf1.cache_path(endpoint, **params)
    if fresh or not path.exists():
        try:
            body = openf1.download(f"{openf1.API}/{endpoint}?{urlencode(params)}")
        except HTTPError as error:
            if error.code != 404:
                raise
            return None
        finally:
            time.sleep(SPACING)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    return path.read_bytes()


# Loading

def _value(x):
    """Missing values as NULL, and numpy numbers as plain ones."""
    return None if pd.isna(x) else x.item() if hasattr(x, "item") else x


def _insert(db: sqlite3.Connection, table: str, key: int, rows: pd.DataFrame) -> None:
    marks = ", ".join("?" * (len(rows.columns) + 1))
    db.executemany(f"INSERT INTO {table} (session_key, {', '.join(rows.columns)}) VALUES ({marks})",
                   [(key, *map(_value, row)) for row in rows.itertuples(index=False)])


def _columns(rows: list[dict], names: dict[str, str]) -> pd.DataFrame:
    """The named columns, empty where the source left one out."""
    return pd.DataFrame(rows).reindex(columns=list(names)).rename(columns=names)


def _fastest_lap(laps: list[dict]) -> tuple[dict, dict] | None:
    """The fastest lap with all three sectors, and the car data to ask for."""
    timed = [lap for lap in laps if lap["lap_duration"] and lap["date_start"]
             and all(lap.get(f"duration_sector_{i}") for i in (1, 2, 3))]
    if not timed:
        return None
    best = min(timed, key=lambda lap: lap["lap_duration"])
    start = pd.Timestamp(best["date_start"]).timestamp()
    margin = telemetry.MARGIN
    return best, {"driver_number": best["driver_number"], "date>": telemetry._stamp(start - margin),
                  "date<": telemetry._stamp(start + best["lap_duration"] + margin)}


def load(db: sqlite3.Connection, session: dict, fetch: Fetch = fetch, fresh: bool = False) -> str:
    """Load one session. Returns "loaded", "replaced" or "unchanged".

    Raises NoData, leaving any earlier copy as it was, if the source has lost the timing.
    """
    key, kind = int(session["session_key"]), session["session_name"]
    answers = {e: fetch(e, fresh=fresh, session_key=key) for e in ENDPOINTS[kind]}
    lap = None
    if kind == "Qualifying" and answers["laps"] and (lap := _fastest_lap(json.loads(answers["laps"]))):
        answers["car_data"] = fetch("car_data", fresh=fresh, session_key=key, **lap[1])

    prints = {e: hashlib.sha256(body).hexdigest() if body else None for e, body in answers.items()}
    before = dict(db.execute("SELECT endpoint, fingerprint FROM loads WHERE session_key = ?", (key,)))
    if before == prints:
        return "unchanged"
    parsed = {e: json.loads(body) if body else [] for e, body in answers.items()}
    held = dict(db.execute("SELECT endpoint, rows FROM loads WHERE session_key = ?", (key,)))
    lost = [e for e, rows in held.items() if rows and not parsed.get(e)]
    if lost:
        raise NoData(f"OpenF1 no longer has {', '.join(lost)}, so the earlier copy was kept")

    with db:  # all of it or none of it
        db.execute("DELETE FROM sessions WHERE session_key = ?", (key,))
        db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?, ?)", (
            key, int(session["year"]), session["circuit_short_name"], kind,
            pd.Timestamp(session["date_start"]).timestamp()))
        db.executemany("INSERT INTO loads VALUES (?, ?, ?, ?)",
                       [(key, e, prints[e], len(parsed[e])) for e in answers])
        _fill(db, key, parsed, lap[0] if lap else None)
        _insert(db, "faults", key, check(db, key))
    return "replaced" if before else "loaded"


def _fill(db: sqlite3.Connection, key: int, parsed: dict[str, list], fastest: dict | None) -> None:
    drivers = _columns(parsed["drivers"], {"driver_number": "number", "name_acronym": "code",
                                           "full_name": "name", "team_name": "team"})
    _insert(db, "drivers", key, drivers.drop_duplicates("number"))
    laps = _columns(parsed["laps"], {"driver_number": "number", "lap_number": "lap", "date_start": "started",
                                     "lap_duration": "seconds", "is_pit_out_lap": "pit_out"})
    laps["started"] = openf1.seconds(laps["started"])
    laps["pit_out"] = laps["pit_out"].eq(True).astype(int)
    _insert(db, "laps", key, laps.drop_duplicates(["number", "lap"], keep="last"))
    if fastest and parsed.get("car_data"):
        car = _columns(parsed["car_data"], {"date": "time", "speed": "speed", "throttle": "throttle",
                                            "brake": "brake", "n_gear": "gear", "rpm": "rpm"})
        car["time"] = openf1.seconds(car["time"]) - pd.Timestamp(fastest["date_start"]).timestamp()
        car.insert(0, "number", fastest["driver_number"])
        car.insert(1, "lap", fastest["lap_number"])
        _insert(db, "telemetry", key, car.drop_duplicates("time"))
    if "stints" not in parsed:
        return

    stints = pd.DataFrame(parsed["stints"])
    if len(stints):
        _insert(db, "stints", key, _columns(parsed["stints"], {
            "driver_number": "number", "stint_number": "stint", "lap_start": "first_lap", "lap_end": "last_lap",
            "compound": "compound", "tyre_age_at_start": "age_at_start"}).drop_duplicates(["number", "stint"]))
    pits = _columns(parsed["pit"], {"driver_number": "number", "lap_number": "lap", "lane_duration": "lane_seconds",
                                    "pit_duration": "older"})
    pits["lane_seconds"] = pits["lane_seconds"].fillna(pits.pop("older"))
    visits = set(zip(pits["number"], pits["lap"]))
    kept = openf1.without_new_tyres(stints, visits) if len(stints) and visits else set()
    pits["new_tyres"] = [int(visit not in kept) for visit in zip(pits["number"], pits["lap"])]
    _insert(db, "pit_visits", key, pits.drop_duplicates(["number", "lap"]))
    messages = _columns(parsed["race_control"], {"date": "time", "lap_number": "lap", "flag": "flag",
                                                 "scope": "scope", "sector": "sector", "message": "text"})
    messages["time"] = openf1.seconds(messages["time"])
    messages.insert(0, "place", range(len(messages)))
    _insert(db, "messages", key, messages)


# Checks

def _read(db: sqlite3.Connection, table: str, key: int) -> pd.DataFrame:
    return pd.read_sql(f"SELECT * FROM {table} WHERE session_key = ?", db, params=(key,)).drop(columns="session_key")


def check(db: sqlite3.Connection, key: int) -> pd.DataFrame:
    """Everything wrong with one session: fault, number, lap, detail and whether to hold the session."""
    faults: list[tuple] = []
    kind = db.execute("SELECT kind FROM sessions WHERE session_key = ?", (key,)).fetchone()[0]
    laps = _read(db, "laps", key)
    if laps.empty:
        faults.append(("no timing", None, None, "The source has no laps", 1))
    elif kind == "Race":
        faults += _check_laps(laps, _read(db, "stints", key), _read(db, "messages", key))
        faults += _check_stints(laps, _read(db, "stints", key))
        faults += _check_pits(db, key)
    else:
        car = _read(db, "telemetry", key)
        if car.empty:
            faults.append(("no telemetry", None, None, "No car data for the fastest lap", 0))
        elif telemetry.frozen(car.rename(columns={"time": "Time"})):
            faults.append(("frozen speed", int(car["number"][0]), int(car["lap"][0]),
                           f"Speed did not change for more than {telemetry.FROZEN} s", 0))
    return pd.DataFrame(faults, columns=["fault", "number", "lap", "detail", "hold"]).astype(
        {"number": "Int64", "lap": "Int64"})


def _check_laps(laps: pd.DataFrame, stints: pd.DataFrame, messages: pd.DataFrame) -> list[tuple]:
    """Laps nobody can place in time, and laps that overlap or leave a gap."""
    faults, expected, missing = [], 0, 0
    halts = messages.loc[openf1.red_flags(messages.rename(columns={"text": "message"})), "time"].to_numpy()
    last_stint = stints.groupby("number")["last_lap"].max()
    for number, own in laps.set_index("lap").groupby("number"):
        end = own["started"] + own["seconds"]
        following = own["started"].reindex(own.index + 1).set_axis(own.index)
        known = set(own.index[end.notna() | following.notna()])
        total = int(max(own.index.max(), last_stint.get(number, 0)))
        lost = sorted(set(range(1, total + 1)) - known)
        if lost and known and total - max(known) <= SLOWING:
            lost = [lap for lap in lost if lap < max(known)]
        expected, missing = expected + total, missing + len(lost)
        faults += [("missing lap", number, lap, "No time for when this lap ended", 0) for lap in lost]
        apart = following - end
        apart = apart[apart.index < own["seconds"].last_valid_index()] if own["seconds"].notna().any() else apart[:0]
        # A race that is stopped picks up again much later, which is not a fault.
        faults += [("clock jump", number, lap, f"The next lap starts {gap:+.1f} s from the end of this one", 0)
                   for lap, gap in apart[apart.abs() > CLOCK].items()
                   if not ((halts >= own["started"][lap]) & (halts <= following[lap])).any()]
    if missing > HOLD_MISSING * expected:
        faults.append(("too much missing", None, None, f"{missing} of {expected} laps have no time", 1))
    return faults


def _check_stints(laps: pd.DataFrame, stints: pd.DataFrame) -> list[tuple]:
    if stints.empty:
        return [("no tyres", None, None, "The source has no stints", 1)]
    faults = []
    for number, own in stints.sort_values(["first_lap", "stint"]).groupby("number"):
        previous = None
        for s in own.itertuples():
            due = previous.last_lap + 1 if previous else 1
            if s.first_lap != due:
                word = "gap" if s.first_lap > due else "overlap"
                faults.append((f"stint {word}", number, s.first_lap, f"Stint {s.stint} should start on lap {due}", 0))
            if pd.isna(s.age_at_start) or pd.isna(s.compound) or s.compound in ("UNKNOWN", "TEST_UNKNOWN"):
                faults.append(("unknown tyre", number, s.first_lap, f"Stint {s.stint} has no tyre or no age", 0))
            previous = s
    for number in sorted(set(laps["number"]) - set(stints["number"])):
        faults.append(("no tyres", number, None, "This car has laps but no stints", 0))
    return faults


def _check_pits(db: sqlite3.Connection, key: int) -> list[tuple]:
    if not db.execute("SELECT rows FROM loads WHERE session_key = ? AND endpoint = 'pit'", (key,)).fetchone()[0]:
        return [("no pit data", None, None, "The source has no pit lane visits", 0)]
    kept = db.execute("SELECT number, lap FROM pit_visits WHERE session_key = ? AND new_tyres = 0", (key,))
    return [("kept its tyres", number, lap, "Went through the pit lane without new tyres", 0) for number, lap in kept]


# Reading

def ready(db: sqlite3.Connection, year: int, kind: str = "Race") -> list[tuple[int, str]]:
    """Session keys and circuits, in date order, that no check has put on hold."""
    return db.execute("""SELECT session_key, circuit FROM sessions s WHERE year = ? AND kind = ?
        AND NOT EXISTS (SELECT 1 FROM faults f WHERE f.session_key = s.session_key AND hold)
        ORDER BY started""", (year, kind)).fetchall()


def openf1_tables(db: sqlite3.Connection, key: int) -> dict[str, pd.DataFrame]:
    """One race in OpenF1's own column names, for code that was written for its answers."""
    def dates(x: pd.Series) -> pd.Series:
        stamps = pd.to_datetime(x, unit="s", utc=True).dt.round("ms")
        return stamps.dt.strftime("%Y-%m-%dT%H:%M:%S.%f+00:00").where(stamps.notna(), None)

    drivers = _read(db, "drivers", key).rename(columns={
        "number": "driver_number", "code": "name_acronym", "name": "full_name", "team": "team_name"})
    laps = _read(db, "laps", key).rename(columns={
        "number": "driver_number", "lap": "lap_number", "seconds": "lap_duration", "pit_out": "is_pit_out_lap"})
    laps["date_start"] = dates(laps.pop("started"))
    laps["is_pit_out_lap"] = laps["is_pit_out_lap"].astype(bool)
    stints = _read(db, "stints", key).rename(columns={
        "number": "driver_number", "stint": "stint_number", "first_lap": "lap_start", "last_lap": "lap_end",
        "age_at_start": "tyre_age_at_start"})
    pits = _read(db, "pit_visits", key).rename(columns={
        "number": "driver_number", "lap": "lap_number", "lane_seconds": "lane_duration"})
    messages = _read(db, "messages", key).sort_values("place").drop(columns="place").rename(columns={
        "lap": "lap_number", "text": "message"})
    messages["date"] = dates(messages.pop("time"))
    return {"laps": laps, "stints": stints, "drivers": drivers, "pits": pits, "messages": messages}


def race_laps(db: sqlite3.Connection, key: int) -> pd.DataFrame:
    """The same table as `openf1.race_laps`, from the store."""
    year, circuit = db.execute("SELECT year, circuit FROM sessions WHERE session_key = ?", (key,)).fetchone()
    race = openf1_tables(db, key)
    return openf1.tidy_laps(f"{year} {circuit}", race["laps"], race["stints"], race["drivers"],
                            race["pits"] if len(race["pits"]) else None, race["messages"])


def export(db: sqlite3.Connection, folder: Path = EXPORT) -> int:
    """Write each race as one file for the browser engines, and a list saying which are on hold."""
    folder.mkdir(parents=True, exist_ok=True)
    listed = []
    for key, year, circuit in db.execute("""SELECT session_key, year, circuit FROM sessions WHERE kind = 'Race'
            AND EXISTS (SELECT 1 FROM laps l WHERE l.session_key = sessions.session_key) ORDER BY started""").fetchall():
        tables = {name: json.loads(t.to_json(orient="records")) for name, t in openf1_tables(db, key).items()}
        (folder / f"{key}.json").write_text(json.dumps(tables), encoding="utf-8")
        held = db.execute("SELECT MAX(hold) FROM faults WHERE session_key = ?", (key,)).fetchone()[0]
        listed.append({"session_key": key, "year": year, "circuit": circuit, "held": bool(held)})
    (folder / "races.json").write_text(json.dumps(listed), encoding="utf-8")
    return len(listed)


# Running

def update(db: sqlite3.Connection, years: tuple[int, ...], fetch: Fetch = fetch, now: float | None = None) -> dict:
    """Bring every finished session of these seasons up to date, and count what was done."""
    now = time.time() if now is None else now
    done = {"loaded": 0, "replaced": 0, "unchanged": 0, "kept": 0}
    for year in years:
        current = year >= pd.Timestamp(now, unit="s").year
        for kind in ENDPOINTS:
            body = fetch("sessions", fresh=current, year=year, session_name=kind)
            for session in json.loads(body) if body else []:
                ended = pd.Timestamp(session["date_end"]).timestamp()
                if session.get("is_cancelled") or now < ended + WAIT:
                    continue
                try:
                    result = load(db, session, fetch, fresh=now < ended + SETTLE)
                except NoData as problem:
                    print(year, session["circuit_short_name"], kind, problem)
                    result = "kept"
                done[result] += 1
    return done


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--year", type=int, action="append", help="a season to bring up to date (default: all)")
    parser.add_argument("--export", action="store_true", help="also write the races for the browser engines")
    options = parser.parse_args()
    db = connect()
    print(update(db, tuple(options.year or YEARS)))
    if options.export:
        print(export(db), "races written to", EXPORT)
    print(pd.read_sql("""SELECT fault, COUNT(*) AS found, COUNT(DISTINCT session_key) AS sessions, SUM(hold) AS holds
                         FROM faults GROUP BY fault ORDER BY found DESC""", db).to_string(index=False))


if __name__ == "__main__":
    main()
