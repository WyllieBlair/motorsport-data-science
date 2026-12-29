"""Say why one lap was slower than another, corner by corner, with nothing left over.

At each point on the circuit, two laps differ in time because one travels further
or because it is slower. A speed difference in turn is the sum of everything the
driver did differently since the corner began. Each metre of that is put down to
whichever pedal differed there, so the causes add up exactly to the time lost.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from racelab.driving import PRESSED

GRID = 1.0  # metres
EARTH = 6_371_000
APEX = 20  # metres either side of the best lap's slowest point used to judge line and grip
FLAT_OUT = 0.95
TURNING = 0.4  # sideways g above which braking counts as braking while turning
GRAVITY = 9.81
CAUSES = {
    "CarriedIn": "Speed carried in",
    "BrakingPoint": "Lifting and braking point",
    "Pressure": "Brake pressure",
    "Response": "Car's response",
    "Release": "Brake release",
    "Rolling": "Coasting",
    "Throttle": "Throttle",
    "Distance": "Longer line",
}


@dataclass
class Trace:
    """One lap with every channel at the same distances as the lap it is compared with."""

    s: np.ndarray  # metres round the lap
    t: np.ndarray  # seconds
    v: np.ndarray  # m/s
    brake: np.ndarray
    throttle: np.ndarray
    yaw_rate: np.ndarray  # rad/s
    abs_on: np.ndarray  # share of the metre with ABS working
    x: np.ndarray  # metres east
    y: np.ndarray  # metres north


def trace(table: pd.DataFrame, seconds: float, length: float) -> Trace:
    """Put the samples of one lap on the shared grid."""
    s = np.arange(0, length, GRID)
    share = np.maximum.accumulate(table["LapDistPct"].to_numpy(float))
    share, first = np.unique(share, return_index=True)
    at = share * length
    clock = np.arange(len(table)) * seconds / len(table)

    def on_grid(values):
        return np.interp(s, at, np.asarray(values, float)[first])

    lat, lon = np.radians(table["Lat"].to_numpy(float)), np.radians(table["Lon"].to_numpy(float))
    return Trace(s, on_grid(clock), on_grid(table["Speed"]), on_grid(table["Brake"]), on_grid(table["Throttle"]),
                 on_grid(table["YawRate"]), on_grid(table["ABSActive"].astype(float)),
                 on_grid(EARTH * lon * np.cos(lat.mean())), on_grid(EARTH * lat))


def brake_model(traces: list[Trace]) -> np.ndarray:
    """What the brake pedal does to this car in a straight line, learned from every lap given.

    Deceleration as a + b * pedal + c * speed squared, with ABS off.
    """
    pedal, speed, slowing = [], [], []
    for lap in traces:
        rate = np.gradient(lap.v**2 / 2, lap.s)
        steady = np.abs(np.gradient(lap.brake, lap.s)) < 0.02
        use = (lap.brake > 0.2) & (np.abs(lap.yaw_rate) < 0.06) & (lap.abs_on == 0) & steady
        pedal.append(lap.brake[use]), speed.append(lap.v[use]), slowing.append(rate[use])
    p, v, a = map(np.concatenate, (pedal, speed, slowing))
    return np.linalg.lstsq(np.c_[np.ones(len(p)), p, v**2], a, rcond=None)[0]


def ledger(lap: Trace, best: Trace, corner, model: np.ndarray) -> dict[str, float]:
    """Seconds lost to each cause in one corner. They add up to Lost exactly."""
    i = slice(int(corner.Start / GRID), int(corner.End / GRID) + 1)
    v, r = lap.v[i], best.v[i]
    lost = float((lap.t[i][-1] - lap.t[i][0]) - (best.t[i][-1] - best.t[i][0]))
    pace, pace_best = np.diff(lap.t[i]) / GRID, np.diff(best.t[i]) / GRID
    mid, mid_best = (v[1:] + v[:-1]) / 2, (r[1:] + r[:-1]) / 2
    length, length_best = pace * mid, pace_best * mid_best  # metres driven per metre of circuit
    out = {"Distance": float(((length - length_best) * (1 / mid + 1 / mid_best) / 2).sum() * GRID)}

    # Each metre's change in v squared over 2 goes to the pedal that differed there.
    change = np.diff(v**2 - r**2) / 2
    b, br = lap.brake[i][1:] >= PRESSED, best.brake[i][1:] >= PRESSED
    th, thr = lap.throttle[i][1:] >= PRESSED, best.throttle[i][1:] >= PRESSED
    low = max(int(v.argmin()), int(r.argmin()))
    both = np.flatnonzero(b & br)
    where = np.arange(len(change))
    started = where < (both[0] if len(both) else low)
    by_pedal = np.where(b & br, model[1] * (lap.brake[i][1:] - best.brake[i][1:]) * GRID, 0)
    flat = started & (lap.throttle[i][1:] >= FLAT_OUT) & (best.throttle[i][1:] >= FLAT_OUT)
    slower = {
        "Straight": np.where(flat, change, 0),
        "BrakingPoint": np.where(started & ~flat & ~(b & br), change, 0),
        "Pressure": by_pedal,
        "Response": np.where(b & br, change - by_pedal, 0),
        "Release": np.where(~started & (b != br), change, 0),
        "Rolling": np.where(~started & ~b & ~br & ~(th & thr), change, 0),
        "Throttle": np.where(~started & ~b & ~br & th & thr, change, 0),
    }
    weight = -(length + length_best) / 2 / (mid * mid_best) * GRID  # seconds per m/s of speed difference
    middle = (v + r) / 2
    apex = int(r.argmin())

    def cost(gap):  # gap is the share of v squared over 2 at each grid point
        speed = gap / middle
        return float(((speed[1:] + speed[:-1]) / 2 * weight).sum()), 3.6 * float(speed[apex])

    out["CarriedIn"], out["ApexCarriedIn"] = cost(np.full(len(v), (v[0] ** 2 - r[0] ** 2) / 2))
    for name, part in slower.items():
        out[name], out[f"Apex{name}"] = cost(np.r_[0, np.cumsum(part)])
    # Two cars flat out on a straight close up by themselves, so that belongs with the speed carried in.
    out["CarriedIn"] += out.pop("Straight")
    out["ApexCarriedIn"] += out.pop("ApexStraight")
    out["Lost"] = lost
    return out


def middle(lap: Trace, best: Trace, corner) -> dict[str, float]:
    """Speed, radius and sideways grip over the same stretch of track, round the best lap's slowest point."""
    i = slice(int(corner.Start / GRID), int(corner.End / GRID) + 1)
    low = i.start + int(best.v[i].argmin())
    near = slice(max(low - APEX, 0), low + APEX + 1)
    seconds, metres = np.gradient(lap.t[near]), np.gradient(lap.t[near]) * lap.v[near]
    turned = abs((lap.yaw_rate[near] * seconds).sum())
    speed, radius = metres.sum() / seconds.sum(), metres.sum() / turned
    return {"Speed": 3.6 * speed, "Radius": radius, "Grip": speed**2 / radius / GRAVITY}


def abs_use(lap: Trace) -> dict[str, float]:
    """Seconds with ABS working, on straights and while turning."""
    seconds = np.gradient(lap.t) * (lap.abs_on > 0)
    turning = np.abs(lap.yaw_rate) * lap.v / GRAVITY >= TURNING
    return {"Straight": float(seconds[~turning].sum()), "Turning": float(seconds[turning].sum())}


def abs_effect(traces: list[Trace]) -> pd.DataFrame:
    """Typical straight-line slowing in g at each brake pressure, with ABS off and on."""
    rows = [pd.DataFrame({"Pedal": lap.brake, "On": lap.abs_on > 0,
                          "Slowing": -np.gradient(lap.v**2 / 2, lap.s) / GRAVITY,
                          "Turning": np.abs(lap.yaw_rate) * lap.v / GRAVITY >= TURNING}) for lap in traces]
    table = pd.concat(rows)
    table = table[~table["Turning"] & (table["Pedal"] > 0.3)]
    band = pd.cut(table["Pedal"], [0.3, 0.5, 0.6, 0.7, 0.8, 1.0],
                  labels=["30 to 50%", "50 to 60%", "60 to 70%", "70 to 80%", "Over 80%"])
    both = table.groupby([band, "On"], observed=False)["Slowing"].agg(["median", "count"]).unstack()
    return pd.DataFrame({"Pedal": both.index, "Off": both["median"][False].to_numpy(),
                         "On": both["median"][True].to_numpy(), "MetresOff": both["count"][False].to_numpy(),
                         "MetresOn": both["count"][True].to_numpy()})


def offset(lap: Trace, best: Trace) -> np.ndarray:
    """Metres to the left of the best lap's path, at each point of the best lap."""
    along = np.c_[np.gradient(best.x), np.gradient(best.y)]
    along[(along == 0).all(axis=1)] = np.nan
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    dx, dy = lap.x - best.x, lap.y - best.y
    return along[:, 0] * dy - along[:, 1] * dx
