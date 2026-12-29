"""Measure how a driver takes each corner, from many laps of the same car and circuit.

Garage 61's lap files have no clock, only samples at a fixed rate, so the rate is
checked against the distance between GPS positions. Every event, such as the start
of braking, is placed between samples by interpolation.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import find_peaks

NEEDED = ["Speed", "LapDistPct", "Brake", "Throttle", "SteeringWheelAngle"]
RATE = 60  # samples a second in iRacing's own telemetry
PIT_LANE, PIT_STOP, OFF_TRACK = 1, 2, 4  # Garage 61's PositionType
EARTH = 6_371_000
STEP = 2.0  # metres between points when laps are laid over each other
DIP = 4.0  # m/s a car must slow by for a corner to count
EARLY = 150  # metres before the typical fastest point to look for laps that brake earlier
STRAYS = 5  # samples from a neighbouring lap that a file may hold
PRESSED, FLAT = 0.05, 0.95
PICK_UP = 0.10
LIFT = 0.10  # a throttle dip this deep counts as a lift
TURNED = 0.2  # share of the corner's peak steering that counts as turning
NEAR = 100  # metres either side of the slowest point in which corrections are counted
CORRECTION = np.radians(4)  # a steering wheel reversal this big counts as a correction
SLOW_LAP = 1.02  # laps this far off the best usually hold a mistake or cold tyres
FEWEST = 5  # laps needed before spread means anything
DRAWS = 2000

MEASURES = {  # name: (label, unit)
    "BrakePoint": ("Braking point", "m before the usual slowest point"),
    "BrakePeak": ("Peak brake", "%"),
    "BrakeRelease": ("Brake release", "s from 90% of peak to off"),
    "TrailBraking": ("Braking while turning", "s"),
    "MinSpeed": ("Slowest speed", "km/h"),
    "Coasting": ("Coasting", "s on neither pedal"),
    "PickUp": ("Throttle pick-up", "m after the usual slowest point"),
    "FullThrottle": ("Full throttle", "m after the usual slowest point"),
    "Lifts": ("Throttle lifts", "per lap"),
    "Corrections": ("Steering corrections", "per lap"),
}


@dataclass
class Lap:
    time: np.ndarray  # seconds from the start of the lap
    distance: np.ndarray  # metres
    speed: np.ndarray  # m/s
    brake: np.ndarray  # 0 to 1
    throttle: np.ndarray  # 0 to 1
    steering: np.ndarray  # radians
    seconds: float
    off_track: np.ndarray  # true where the car was off the circuit


def sample_rate(table: pd.DataFrame) -> float:
    """Samples a second: the distance speed predicts per sample, against the distance GPS shows."""
    if not {"Lat", "Lon"} <= set(table):
        return RATE
    lat, lon = np.radians(table["Lat"].to_numpy(float)), np.radians(table["Lon"].to_numpy(float))
    moved = EARTH * np.hypot(np.diff(lat), np.diff(lon) * np.cos(lat[:-1])).sum()
    if not moved:
        return RATE
    rate = table["Speed"].sum() / moved
    return RATE if abs(rate / RATE - 1) < 0.03 else rate


def read(path: Path) -> pd.DataFrame | None:
    """The samples of one lap file, or None if it is not a full lap without a pit visit."""
    table = pd.read_csv(path)
    if missing := set(NEEDED) - set(table):
        raise ValueError(f"{Path(path).name} has no column for {', '.join(sorted(missing))}")
    table = table.dropna(subset=NEEDED).reset_index(drop=True)
    share = table["LapDistPct"].to_numpy(float)
    if share.max() > 1.5:
        share = share / 100
    # A file can hold a sample or two from the laps either side, across the start line.
    lap = np.cumsum(np.r_[0, np.diff(share) < -0.5])
    longest = np.bincount(lap).argmax()
    if (lap != longest).sum() > STRAYS:
        return None
    table, share = table[lap == longest].reset_index(drop=True), share[lap == longest]
    if len(share) < 100 or share.min() > 0.01 or share.max() < 0.99 or np.abs(np.diff(share)).max() > 0.02:
        return None
    place = table.get("PositionType", pd.Series(0, index=table.index))
    if place.isin([PIT_LANE, PIT_STOP]).any():
        return None
    return table.assign(LapDistPct=share)


def load(path: Path, seconds: float | None = None) -> Lap | None:
    """One lap file, or None if it is not a full lap without a pit visit."""
    table = read(path)
    if table is None:
        return None
    share, place = table["LapDistPct"].to_numpy(), table.get("PositionType", pd.Series(0, index=table.index))
    pedals = {}
    for name in ("Brake", "Throttle"):
        pedal = table[name].to_numpy(float)
        pedals[name] = (pedal / 100 if pedal.max() > 1.5 else pedal).clip(0, 1)
    rate = len(table) / seconds if seconds else sample_rate(table)
    speed = table["Speed"].to_numpy(float)
    length = speed.sum() / rate / (share[-1] - share[0])
    return Lap(np.arange(len(table)) / rate, np.maximum.accumulate(share) * length, speed, pedals["Brake"],
               pedals["Throttle"], table["SteeringWheelAngle"].to_numpy(float), seconds or len(table) / rate,
               (place == OFF_TRACK).to_numpy())


def load_all(paths: dict[Path, float | None]) -> list[Lap]:
    """Full laps at a representative pace, on one shared distance scale."""
    laps = [lap for path, seconds in paths.items() if (lap := load(path, seconds))]
    if not laps:
        raise ValueError("None of the files holds a full lap")
    best = min(lap.seconds for lap in laps)
    laps = [lap for lap in laps if lap.seconds <= SLOW_LAP * best]
    if len(laps) < FEWEST:
        raise ValueError(f"{len(laps)} usable laps, but at least {FEWEST} are needed")
    # Wheel speed and line change the summed distance slightly, so share one length.
    ends = np.array([lap.distance[-1] for lap in laps])
    if np.ptp(ends) > 0.03 * np.median(ends):
        raise ValueError("These laps are not all from the same circuit")
    for lap, end in zip(laps, ends):
        lap.distance = lap.distance * np.median(ends) / end
    return laps


def on_grid(laps: list[Lap], channel: str) -> tuple[np.ndarray, np.ndarray]:
    """One channel of every lap at the same distances: (distances, laps by distances)."""
    grid = np.arange(0, min(lap.distance[-1] for lap in laps), STEP)
    return grid, np.array([np.interp(grid, lap.distance, getattr(lap, channel)) for lap in laps])


def corners(laps: list[Lap]) -> pd.DataFrame:
    """Where each corner starts, is slowest and ends, from the typical lap.

    Corners split at the fastest point between them, or just before the earliest
    braking on any lap if that comes sooner. The start and finish line are also
    edges, so a corner is never split between two laps.
    """
    grid, speeds = on_grid(laps, "speed")
    braking = (on_grid(laps, "brake")[1] >= PRESSED).any(axis=0)
    typical = np.median(speeds, axis=0)
    slowest = find_peaks(-typical, prominence=DIP, distance=int(50 / STEP))[0]
    if not len(slowest):
        raise ValueError("No corners found")
    edges = [0]
    for a, b in zip(slowest, slowest[1:]):
        fastest = a + int(typical[a:b].argmax())
        nearest = max((a + fastest) // 2, fastest - int(EARLY / STEP))  # stay clear of the last corner
        early = braking[nearest:fastest]
        edges.append(max(nearest, nearest + int(early.argmax()) - int(10 / STEP)) if early.any() else fastest)
    edges.append(len(grid) - 1)
    return pd.DataFrame({"Corner": np.arange(1, len(slowest) + 1), "Start": grid[edges[:-1]],
                         "Slowest": grid[slowest], "End": grid[edges[1:]]})


def crossing(x: np.ndarray, y: np.ndarray, i: int, level: float) -> float:
    """Where y passes the level between samples i-1 and i, on the x axis."""
    if i == 0 or y[i] == y[i - 1]:
        return float(x[i])
    return float(x[i - 1] + (level - y[i - 1]) / (y[i] - y[i - 1]) * (x[i] - x[i - 1]))


def dips(values: np.ndarray, size: float) -> int:
    """Times the values fall by at least size and then rise by at least size."""
    count, falling, extreme = 0, False, values[0] if len(values) else 0.0
    for v in values:
        if falling:
            extreme = min(extreme, v)
            if v >= extreme + size:
                count, falling, extreme = count + 1, False, v
        else:
            extreme = max(extreme, v)
            if v <= extreme - size:
                falling, extreme = True, v
    return count


def measure(lap: Lap, corner) -> dict[str, float]:
    """One driver's inputs through one corner on one lap.

    Distances are from the corner's usual slowest point, so laps can be compared.
    A corner where the car left the circuit is left empty: it is not a fair time.
    """
    inside = slice(*np.searchsorted(lap.distance, [corner.Start, corner.End]))
    t, d, v = lap.time[inside], lap.distance[inside], lap.speed[inside]
    brake, throttle, steering = lap.brake[inside], lap.throttle[inside], lap.steering[inside]
    low = int(v.argmin())
    out = dict.fromkeys(["Time", *MEASURES], np.nan)
    if lap.off_track[inside].any():
        return out
    out["Time"] = float(np.diff(np.interp([corner.Start, corner.End], lap.distance, lap.time))[0])
    out["MinSpeed"] = 3.6 * v[low]
    out["Coasting"] = float(((brake < PRESSED) & (throttle < PRESSED)).sum() * (t[1] - t[0]))

    # A chicane turns both ways, so each direction is taken on its own.
    turning = np.abs(steering) > TURNED * np.abs(steering).max()
    close = np.abs(d - corner.Slowest) < NEAR
    ways = np.split(np.arange(len(steering)), np.flatnonzero(np.diff(np.sign(steering))) + 1)
    out["Corrections"] = 0
    for way in ways:
        held = way[(turning & close)[way]]
        if len(held):
            out["Corrections"] += dips(np.abs(steering[held[0]:held[-1] + 1]), CORRECTION)

    search = low
    peak = int(brake.argmax())
    if brake[peak] > 2 * PRESSED:
        on = int((brake >= PRESSED).argmax())  # the first touch, as some corners are braked for in two steps
        after = brake[peak:] < PRESSED
        off = peak + int(after.argmax()) if after.any() else len(brake) - 1
        hard = off - int((brake[on:off][::-1] >= 0.9 * brake[peak]).argmax())  # first sample below 90%
        out["BrakePoint"] = corner.Slowest - crossing(d, brake, on, PRESSED)
        out["BrakePeak"] = 100 * brake[peak]
        out["BrakeRelease"] = crossing(t, brake, off, PRESSED) - crossing(t, brake, hard, 0.9 * brake[peak])
        out["TrailBraking"] = float(turning[on:off].sum() * (t[1] - t[0]))
        search = off
    if (throttle[:max(search, low) + 1] < PICK_UP).any():  # flat or part throttle all the way has no pick-up
        begin = min(search, low)
        off_pedal = begin + int((throttle[begin:] < PICK_UP).argmax())
        on_again = throttle[off_pedal:] >= PICK_UP
        if on_again.any():
            up = off_pedal + int(on_again.argmax())
            out["PickUp"] = crossing(d, throttle, up, PICK_UP) - corner.Slowest
            full = throttle[up:] >= FLAT
            if full.any():
                at = up + int(full.argmax())
                out["FullThrottle"] = crossing(d, throttle, at, FLAT) - corner.Slowest
            out["Lifts"] = dips(throttle[up:], LIFT)
    return out


def measure_all(laps: list[Lap], places: pd.DataFrame) -> pd.DataFrame:
    """One row per lap and corner. Laps are numbered from quickest to slowest."""
    ranked = sorted(laps, key=lambda lap: lap.seconds)
    return pd.DataFrame([{"Lap": i, "Corner": c.Corner, **measure(lap, c)}
                         for i, lap in enumerate(ranked, 1) for c in places.itertuples()])


def summary(table: pd.DataFrame) -> pd.DataFrame:
    """Per corner: the typical value and lap-to-lap spread of each measure, and time within reach."""
    by = table.groupby("Corner")
    typical = by["Time"].median()
    out = pd.DataFrame({"Laps": by["Time"].count(), "Time": typical, "WithinReach": typical - by["Time"].min(),
                        "TimeSpread": by["Time"].std()})
    for name in MEASURES:
        # Counts are averaged, since the median of 0, 0, 1 hides the correction.
        out[name] = by[name].mean() if name in ("Lifts", "Corrections") else by[name].median()
        out[f"{name}Spread"] = by[name].std()
    return out.reset_index()


def against(reference: Lap, laps: list[Lap], places: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    """Each corner of one other lap, such as the driver's best, beside the typical lap.

    Lost is the typical time minus the reference time, so positive means slower.
    """
    scale = laps[0].distance[-1] / reference.distance[-1]
    if abs(scale - 1) > 0.03:
        raise ValueError("The reference lap is not from the same circuit")
    reference.distance = reference.distance * scale
    typical = summary(table).set_index("Corner")
    other = pd.DataFrame([{"Corner": c.Corner, **measure(reference, c)} for c in places.itertuples()])
    other = other.set_index("Corner")
    out = pd.DataFrame({"Lost": typical["Time"] - other["Time"]})
    for name in MEASURES:
        out[name], out[f"{name}Reference"] = typical[name], other[name]
    return out.reset_index()


def habits(table: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    """Seconds per corner that go with a typical change in each measure, with 95% intervals over laps.

    Each corner is compared only with itself, and each lap with its own average,
    so tyres warming up over a run do not look like a habit. This shows what the driver's
    quicker laps have in common, not what would happen if one thing changed.
    """
    centred = table.set_index(["Lap", "Corner"]).astype(float)
    for _ in range(10):  # repeated, since a corner left out of a lap unbalances the averages
        centred = centred - centred.groupby("Corner").transform("mean")
        centred = centred - centred.groupby("Lap").transform("mean")
    laps = table["Lap"].unique()
    rng = np.random.default_rng(seed)
    draws = rng.integers(len(laps), size=(DRAWS, len(laps)))
    rows = []
    for name in MEASURES:
        pair = centred[[name, "Time"]].dropna()
        size = pair[name].std()
        if len(pair) < 2 * FEWEST or not size > 0:
            continue
        x, y = pair[name] / size, pair["Time"]
        xy = (x * y).groupby("Lap").sum().reindex(laps, fill_value=0).to_numpy()
        xx = (x * x).groupby("Lap").sum().reindex(laps, fill_value=0).to_numpy()
        below = xx[draws].sum(axis=1)
        drawn = xy[draws].sum(axis=1)[below > 0] / below[below > 0]
        low, high = np.percentile(drawn, [2.5, 97.5])
        rows.append({"Measure": name, "TypicalChange": size, "Seconds": xy.sum() / xx.sum(),
                     "Low": low, "High": high})
    return pd.DataFrame(rows)
