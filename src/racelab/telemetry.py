"""Qualifying laps rebuilt from OpenF1 car data, and compared by distance.

The feed samples about four times a second. Speed is smooth but drifts when it
is added up into distance. Position does not drift, but each sample is several
metres out, because its timestamp is rounded. So speed gives the shape of a lap,
position corrects the drift, and official sector times pin it down.

Distances are in metres along a reference line shared by every lap of a session,
starting at the finish line. Times are in seconds from the start of the lap.
"""

from dataclasses import dataclass, replace
from urllib.error import HTTPError

import numpy as np
import pandas as pd

from racelab import openf1

MARGIN = 5  # seconds of data fetched either side of a lap
DRY = {"SOFT", "MEDIUM", "HARD"}
MIN_LAPS = 8  # laps needed to draw a reference line
SEGMENTS = 3  # Q1, Q2 and Q3

POSITION_NOISE = 4.0  # metres, the scatter of position samples about a smooth lap
DRIFT = 0.2  # metres per root second, how fast summed speed may wander from the truth
JITTER = 0.06  # seconds, the scatter of sample times that explains the position noise
PIN = 0.1  # metres, how tightly a lap is held to the official timing lines
KNOT = 1.0  # seconds between drift corrections
SEARCH = 200  # metres either side of the expected place to look for a car
SMOOTH = 8.0  # metres, averaging width of the reference line
STEP = 2.0  # metres between points of the reference line

BANDS = [150, 220, 280]  # km/h
ZONES = ["Under 150 km/h", "150 to 220 km/h", "220 to 280 km/h", "Over 280 km/h"]
FULL_THROTTLE = 95  # percent
OPEN = 10  # DRS codes from here up mean the flap is open
PEDALS = ["Braking", "Cornering", "Full throttle"]


@dataclass
class Lap:
    """Samples of one lap, with times counted from its start."""

    driver: str
    lines: np.ndarray  # official times at the start, both sector lines and the finish
    car: pd.DataFrame  # Time, Speed (m/s), Throttle, Brake, Flap (DRS open)
    position: pd.DataFrame  # Time, X, Y, Z (m)
    compound: str = ""

    @property
    def duration(self) -> float:
        return float(self.lines[-1])


@dataclass
class Trace:
    """One lap as time and speed at every point of the reference grid."""

    driver: str
    time: np.ndarray
    speed: np.ndarray
    throttle: np.ndarray
    brake: np.ndarray
    flap: np.ndarray


# Data

def _stamp(time: float) -> str:
    return pd.Timestamp(time, unit="s").strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]


def qualifying_times(year: int, circuit: str) -> pd.DataFrame:
    """Each driver's official best time in Q1, Q2 and Q3, in finishing order."""
    key = openf1.session_key(year, circuit, "Qualifying")
    drivers = openf1.get("drivers", session_key=key).set_index("driver_number")
    result = openf1.get("session_result", session_key=key).set_index("driver_number")
    times = [(list(t) + [None] * SEGMENTS)[:SEGMENTS] if isinstance(t, list) else [None] * SEGMENTS
             for t in result["duration"]]
    table = pd.DataFrame(times, index=result.index, columns=["Q1", "Q2", "Q3"], dtype=float)
    table.insert(0, "Driver", drivers["name_acronym"].reindex(table.index))
    table.insert(1, "Team", drivers["team_name"].reindex(table.index))
    table.insert(2, "Position", result["position"])
    return table.sort_values("Position").rename_axis("Number").reset_index()


def last_shared_segment(a: pd.Series, b: pd.Series) -> str | None:
    """The latest part of qualifying in which both drivers set a time."""
    shared = [q for q in ("Q1", "Q2", "Q3") if pd.notna(a[q]) and pd.notna(b[q])]
    return shared[-1] if shared else None


def fetch_lap(year: int, circuit: str, number: int, driver: str, lap_time: float) -> Lap | None:
    """The lap on which a driver set an official time, or None if it was not recorded in full."""
    key = openf1.session_key(year, circuit, "Qualifying")
    laps = openf1.get("laps", session_key=key)
    match = laps[(laps["driver_number"] == number) & ((laps["lap_duration"] - lap_time).abs() < 0.0015)]
    sectors = match[[f"duration_sector_{i}" for i in (1, 2, 3)]].to_numpy(dtype=float)
    if match.empty or np.isnan(sectors[0]).any() or abs(sectors[0].sum() - lap_time) > 0.005:
        return None
    start = float(openf1.seconds(match["date_start"]).iloc[0])
    window = {"date>": _stamp(start - MARGIN), "date<": _stamp(start + lap_time + MARGIN)}
    try:
        car, position = (openf1.get(e, session_key=key, driver_number=number, **window)
                         for e in ("car_data", "location"))
    except HTTPError as error:
        if error.code != 404:
            raise
        return None
    car, position = (t.assign(Time=openf1.seconds(t["date"]) - start).drop_duplicates("Time")
                     .sort_values("Time", ignore_index=True) for t in (car, position))
    lines = np.r_[0, np.cumsum(sectors[0])]
    lines[-1] = lap_time
    stints = openf1.get("stints", session_key=key)
    own = stints[(stints["driver_number"] == number)
                 & (stints["lap_start"] <= match["lap_number"].iloc[0])
                 & (stints["lap_end"] >= match["lap_number"].iloc[0])]
    return Lap(
        driver, lines,
        pd.DataFrame({"Time": car["Time"], "Speed": car["speed"] / 3.6,
                      "Throttle": car["throttle"].clip(0, 100), "Brake": car["brake"] > 0,
                      "Flap": car["drs"] >= OPEN if "drs" in car else False}),
        pd.DataFrame({"Time": position["Time"], "X": position["x"] / 10, "Y": position["y"] / 10,
                      "Z": position["z"] / 10}),
        str(own["compound"].iloc[0]) if len(own) else "",
    )


# Distance

def summed_speed(lap: Lap, times: np.ndarray) -> np.ndarray:
    """Distance covered since the start of the lap, from speed alone."""
    t, v = lap.car["Time"].to_numpy(), lap.car["Speed"].to_numpy()
    # Speed is a straight line between samples, so its sum is exact with midpoints added.
    grid = np.union1d(np.union1d(t, times), [0.0])
    speed = np.interp(grid, t, v)
    distance = np.r_[0, np.cumsum((speed[1:] + speed[:-1]) / 2 * np.diff(grid))]
    return np.interp(times, grid, distance) - np.interp(0.0, grid, distance)


class Reference:
    """A closed line through the pooled positions of every lap of a session."""

    def __init__(self, laps: list[Lap]):
        first = laps[0].position
        inside = first[first["Time"].between(0, laps[0].duration)]
        self._set(inside[["X", "Y", "Z"]].to_numpy())
        for _ in range(2):  # the first pass follows one lap's noise, the second an average
            self._set(self._average(laps))

    def _set(self, points: np.ndarray) -> None:
        closed = np.vstack([points, points[:1]])
        along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))]
        self.length = float(along[-1])
        self.s = np.linspace(0, self.length, int(self.length / STEP), endpoint=False)
        self.points = np.column_stack([np.interp(self.s, along, c) for c in closed.T])

    def _average(self, laps: list[Lap]) -> np.ndarray:
        s, points = [], []
        for lap in laps:
            inside = lap.position["Time"].between(0, lap.duration).to_numpy()
            s.append(self.project(lap)[inside] % self.length)
            points.append(lap.position.loc[inside, ["X", "Y", "Z"]].to_numpy())
        s, points = np.concatenate(s), np.vstack(points)
        reach = 4 * SMOOTH
        s = np.r_[s - self.length, s, s + self.length]  # so the ends of the lap meet
        order = np.argsort(s)
        s, points = s[order], np.tile(points, (3, 1))[order]
        line = np.empty_like(self.points)
        for i, here in enumerate(self.s):
            near = slice(*np.searchsorted(s, [here - reach, here + reach]))
            away = s[near] - here
            weight = np.exp(-0.5 * (away / SMOOTH) ** 2)
            # The height at zero of a weighted straight-line fit.
            total, first, second = weight.sum(), weight @ away, weight @ away**2
            line[i] = (weight * (second - first * away)) @ points[near] / (total * second - first**2)
        return line

    def project(self, lap: Lap) -> np.ndarray:
        """Distance along the line of each position sample. Before the start is negative."""
        times = lap.position["Time"].to_numpy()
        expected = summed_speed(lap, times)
        expected *= self.length / summed_speed(lap, np.array([lap.duration]))[0]
        points = lap.position[["X", "Y", "Z"]].to_numpy()
        out = np.empty(len(times))
        for i, (point, near) in enumerate(zip(points, expected)):
            # Only look near the expected place, so a circuit that crosses itself is no problem.
            index = np.arange(int((near - SEARCH) // STEP), int((near + SEARCH) // STEP) + 1)
            line = self.points[index % len(self.s)]
            j = int(((line - point) ** 2).sum(axis=1).argmin())
            j = min(max(j, 1), len(index) - 2)
            before, after = line[j - 1], line[j + 1]
            chord = after - before
            part = np.clip((point - before) @ chord / (chord @ chord), 0, 1)
            out[i] = (index[j] - 1 + 2 * part) * self.length / len(self.s)
        return out


def distance_at(lap: Lap, times: np.ndarray, projected: np.ndarray | None,
                pins: tuple[np.ndarray, np.ndarray] | None = None, drift: float = DRIFT) -> np.ndarray:
    """Distance along the reference line at each time.

    Fits summed speed to the projected positions, allowing for a scale, a clock
    offset between the two feeds and a slowly wandering correction. pins are
    (times, distances) the lap must pass through.
    """
    knots = np.arange(-MARGIN, lap.duration + MARGIN + KNOT, KNOT)

    def design(t: np.ndarray) -> np.ndarray:
        wander = np.zeros((len(t), len(knots)))
        i = np.clip(np.searchsorted(knots, t) - 1, 0, len(knots) - 2)
        part = np.clip((t - knots[i]) / KNOT, 0, 1)
        wander[np.arange(len(t)), i], wander[np.arange(len(t)), i + 1] = 1 - part, part
        # The scale and clock offset carry weak limits of 2% and 0.2 s.
        speed = np.interp(t, lap.car["Time"], lap.car["Speed"])
        return np.column_stack([summed_speed(lap, t) * 0.02, speed * 0.2, wander])

    width = len(knots) + 2
    smooth = np.zeros((len(knots) - 1, width))
    smooth[:, 2:] = np.diff(np.eye(len(knots)), axis=0)
    rows = [np.eye(2, width), smooth / (drift * np.sqrt(KNOT))]
    targets = [np.zeros(2), np.zeros(len(knots) - 1)]
    if projected is not None:
        at = lap.position["Time"].to_numpy()
        keep = (at > lap.car["Time"].iloc[0]) & (at < lap.car["Time"].iloc[-1])
        rows.append(design(at[keep]) / POSITION_NOISE)
        targets.append((projected[keep] - summed_speed(lap, at[keep])) / POSITION_NOISE)
    if pins is not None:
        rows.append(design(pins[0]) / PIN)
        targets.append((pins[1] - summed_speed(lap, pins[0])) / PIN)
    fit = np.linalg.lstsq(np.vstack(rows), np.concatenate(targets), rcond=None)[0]
    return summed_speed(lap, times) + design(times) @ fit


def timing_lines(laps: list[Lap], projected: list[np.ndarray], length: float) -> np.ndarray:
    """Where the start, sector and finish lines are, from when each lap crossed them."""
    crossed = np.array([distance_at(lap, lap.lines, p) for lap, p in zip(laps, projected)])
    lines = np.median(crossed, axis=0)
    start = np.median(np.r_[crossed[:, 0], crossed[:, 3] - length])
    lines[[0, 3]] = start, start + length
    return lines


def clock_error(lap: Lap, projected: np.ndarray, lines: np.ndarray, used: list[int] | None = None) -> float:
    """Seconds by which the telemetry clock is ahead of official timing on this lap."""
    ahead = distance_at(lap, lap.lines, projected) - lines
    speed = np.interp(lap.lines, lap.car["Time"], lap.car["Speed"])
    return float(np.mean((ahead / speed)[used or [0, 1, 2, 3]]))


def shift_clock(lap: Lap, error: float) -> Lap:
    return replace(lap, car=lap.car.assign(Time=lap.car["Time"] + error),
                   position=lap.position.assign(Time=lap.position["Time"] + error))


def trace(lap: Lap, projected: np.ndarray, lines: np.ndarray, grid: np.ndarray) -> Trace:
    """Rebuild a lap so that it crosses every timing line at its official time."""
    times = np.linspace(-1, lap.duration + 1, int(100 * (lap.duration + 2)))
    distance = np.maximum.accumulate(distance_at(lap, times, projected, (lap.lines, lines)))
    at = np.interp(grid, distance + np.arange(len(distance)) * 1e-9, times)
    at[0], at[-1] = 0.0, lap.duration
    car = lap.car
    return Trace(lap.driver, at, np.interp(at, car["Time"], car["Speed"]),
                 np.interp(at, car["Time"], car["Throttle"]),
                 np.interp(at, car["Time"], car["Brake"].astype(float)),
                 np.interp(at, car["Time"], car["Flap"].astype(float)))


@dataclass
class Session:
    """Every lap of a session rebuilt on one reference line."""

    reference: Reference
    grid: np.ndarray  # metres from the finish line
    lines: np.ndarray  # metres along the reference line of the start, sector and finish lines
    laps: list[Lap]
    projected: list[np.ndarray]
    traces: list[Trace]
    clock: np.ndarray  # seconds the telemetry clock was out on each lap
    check: np.ndarray  # seconds of error at the two sector lines before using them


def rebuild(laps: list[Lap]) -> Session:
    reference = Reference(laps)
    projected = [reference.project(lap) for lap in laps]
    lines = timing_lines(laps, projected, reference.length)
    ends = [0, 3]

    # Check first: place each lap using only its start and finish, and see how
    # far apart the laps are when they cross the sector lines.
    crossed, speed = [], []
    for lap, p in zip(laps, projected):
        lap = shift_clock(lap, clock_error(lap, p, lines, ends))
        crossed.append(distance_at(lap, lap.lines[1:3], p, (lap.lines[ends], lines[ends])))
        speed.append(np.interp(lap.lines[1:3], lap.car["Time"], lap.car["Speed"]))
    crossed = np.array(crossed)
    check = (crossed - np.median(crossed, axis=0)) / np.array(speed)

    # Then use every line, placing the sector lines where the aligned laps crossed them.
    lines[1:3] = np.median(crossed, axis=0)
    clock = np.array([clock_error(lap, p, lines) for lap, p in zip(laps, projected)])
    laps = [shift_clock(lap, error) for lap, error in zip(laps, clock)]
    grid = np.linspace(lines[0], lines[3], int(reference.length / STEP) + 1)
    traces = [trace(lap, p, lines, grid) for lap, p in zip(laps, projected)]
    return Session(reference, grid - lines[0], lines, laps, projected, traces, clock, check)


# Whole sessions

def pairs(times: pd.DataFrame) -> list[tuple]:
    """Teammates, and the first two on the grid, with the last segment they both ran in."""
    groups = [("Teammates", g) for _, g in times.groupby("Team") if len(g) == 2]
    groups.append(("Front two", times.head(2)))
    out = []
    for kind, group in groups:
        a, b = (row for _, row in group.iterrows())
        segment = last_shared_segment(a, b)
        if segment:
            a, b = sorted((a, b), key=lambda row: row[segment])
            out.append((kind, segment, a, b))
    return out


def fetch_session(year: int, circuit: str) -> tuple[list[Lap], list[dict]]:
    """Every lap needed to compare teammates and the front two, and one row per pair.

    i and j are the places of the faster and slower lap in the list, or None if
    that lap was not recorded in full.
    """
    laps, place, rows = [], {}, []
    for kind, segment, a, b in pairs(qualifying_times(year, circuit)):
        for row in (a, b):
            lap_id = (row["Driver"], row[segment])
            if lap_id not in place:
                lap = fetch_lap(year, circuit, int(row["Number"]), *lap_id)
                place[lap_id] = len(laps) if lap else None
                laps += [lap] if lap else []
        rows.append({"Circuit": circuit, "Kind": kind, "Segment": segment, "Team": a["Team"],
                     "Faster": a["Driver"], "Slower": b["Driver"], "Gap": b[segment] - a[segment],
                     "LapTime": a[segment], "i": place[a["Driver"], a[segment]],
                     "j": place[b["Driver"], b[segment]]})
    return laps, rows


def usable(laps: list[Lap]) -> bool:
    """Whether a session has enough laps, all on dry tyres."""
    return len(laps) >= MIN_LAPS and {lap.compound for lap in laps} <= DRY


def load_session(year: int, circuit: str) -> tuple[Session | None, list[dict]]:
    """The rebuilt session, or None if it was wet, and one row per pair as in fetch_session."""
    laps, rows = fetch_session(year, circuit)
    if not usable(laps):
        return None, rows
    return rebuild(laps), rows


def pole_lap(session: Session, rows: list[dict]) -> int:
    """The place of the fastest lap of the last segment, which set pole."""
    return next(row["i"] for row in rows if row["Kind"] == "Front two")


# Comparison

def speed_zones(traces: list[Trace]) -> np.ndarray:
    """Which speed band each step of the grid is in, on average over a session.

    A clock error moves time from the exit of a corner to its entry. A speed
    band is entered and left at the same speed, so the two cancel. Boundaries
    come from every lap, so one lap's errors cannot move them.
    """
    speed = np.mean([t.speed for t in traces], axis=0)[1:] * 3.6
    return np.array(ZONES)[np.digitize(speed, BANDS)]


def pedal_zones(traces: list[Trace]) -> np.ndarray:
    """Braking, cornering and full throttle. Kept to show that this split cannot be trusted."""
    brake = np.mean([t.brake for t in traces], axis=0)[1:]
    throttle = np.mean([t.throttle for t in traces], axis=0)[1:]
    return np.where(brake >= 0.5, PEDALS[0], np.where(throttle >= FULL_THROTTLE, PEDALS[2], PEDALS[1]))


def zone_gains(a: Trace, b: Trace, zone: np.ndarray) -> pd.DataFrame:
    """Seconds a gains on b in each zone, which add up to the official gap, and seconds spent there."""
    gained = np.diff(b.time) - np.diff(a.time)
    spent = (np.diff(b.time) + np.diff(a.time)) / 2
    table = pd.DataFrame({"Zone": zone, "Gain": gained, "Seconds": spent})
    return table.groupby("Zone").sum()


def resampled(lap: Lap, built: Trace, lines: np.ndarray, grid: np.ndarray,
              rng: np.random.Generator) -> tuple[Lap, np.ndarray]:
    """The feed that might have been recorded had the rebuilt lap been the truth."""
    def when(times: pd.Series) -> np.ndarray:
        t = times.to_numpy()
        return t + rng.normal(0, JITTER, len(t))

    def outside(values: np.ndarray, t: np.ndarray, column: str) -> np.ndarray:
        beyond = (t < 0) | (t > lap.duration)
        return np.where(beyond, np.interp(t, lap.car["Time"], lap.car[column]), values)

    t = when(lap.car["Time"])
    car = lap.car.assign(Speed=np.round(outside(np.interp(t, built.time, built.speed), t, "Speed") * 3.6) / 3.6,
                         Throttle=outside(np.interp(t, built.time, built.throttle), t, "Throttle"),
                         Brake=outside(np.interp(t, built.time, built.brake), t, "Brake") > 0.5)
    t = when(lap.position["Time"])
    length = lines[3] - lines[0]
    place = np.interp(t, built.time, grid + lines[0])
    place = np.where(t < 0, lines[0] + t * built.speed[0], place)
    place = np.where(t > lap.duration, lines[0] + length + (t - lap.duration) * built.speed[-1], place)
    return replace(lap, car=car), place


def split_error(session: Session, i: int, j: int, zone: np.ndarray, runs: int,
                rng: np.random.Generator) -> pd.Series:
    """Typical error in each zone's gain, from simulated feeds of two laps already known."""
    truth = zone_gains(session.traces[i], session.traces[j], zone)["Gain"]
    squares = []
    for _ in range(runs):
        pair = []
        for k in (i, j):
            lap, place = resampled(session.laps[k], session.traces[k], session.lines, session.grid, rng)
            pair.append(trace(lap, place, session.lines, session.grid + session.lines[0]))
        squares.append((zone_gains(*pair, zone)["Gain"] - truth) ** 2)
    return pd.DataFrame(squares).mean() ** 0.5
