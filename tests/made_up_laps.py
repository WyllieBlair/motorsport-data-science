"""Made-up laps whose braking points, pick-ups and corrections are known exactly.

They look like Garage 61 lap files but come from no real car or driver, so they
only show that the measurements work. No result on the site may use them.
"""

import numpy as np
import pandas as pd

RATE, LENGTH = 60, 3000
BEST = [  # each corner of the made-up circuit, driven as intended
    {"apex": 700, "brake": 110, "slowest": 28.0, "pickup": 15, "full": 70, "angle": 1.6},
    {"apex": 1350, "brake": 70, "slowest": 40.0, "pickup": 5, "full": 40, "angle": -1.0},
    {"apex": 2200, "brake": 140, "slowest": 20.0, "pickup": 20, "full": 90, "angle": 2.4},
]
TOP, START = 75.0, 60.0
RELEASE = 0.7  # the brake eases off over this last share of the braking zone
PEAK = 0.85


def lap_file(corners: list[dict], noise: float = 0.0, seed: int = 0) -> pd.DataFrame:
    """A lap as Garage 61 would export it: sampled at a fixed rate, with no clock."""
    rng = np.random.default_rng(seed)
    s = np.arange(0, LENGTH + 0.5, 0.5)
    v2, brake, steer = np.full(len(s), TOP**2), np.zeros(len(s)), np.zeros(len(s))
    throttle = np.ones(len(s))
    v2 = np.minimum(v2, START**2 + 9 * s)
    for c in corners:  # speed out of each corner, then speed into the next
        after = s >= c["apex"]
        v2[after] = np.minimum(TOP**2, c["slowest"] ** 2 + 9 * (s[after] - c["apex"]))
        x = s - c["apex"]
        zone = (x >= -c["brake"]) & (x < 0)
        entry = v2[zone][0]
        v2[zone] = c["slowest"] ** 2 + (entry - c["slowest"] ** 2) * -x[zone] / c["brake"]
        ease = c["brake"] * RELEASE
        brake[zone] = PEAK * np.clip(-x[zone] / ease, 0, 1)
        throttle[(x >= -c["brake"]) & (x < c["pickup"])] = 0
        rise = (x >= c["pickup"]) & (x < c["full"])
        throttle[rise] = (x[rise] - c["pickup"]) / (c["full"] - c["pickup"])
        near = np.abs(x) < 60
        steer[near] = c["angle"] * np.cos(np.pi * x[near] / 120)
        for at in c.get("corrections", []):  # a brief unwinding of the wheel, then back
            steer -= np.sign(c["angle"]) * 0.25 * np.exp(-(((x - at) / 4) ** 2))
        for at in c.get("lifts", []):
            throttle -= 0.4 * np.exp(-(((x - at) / 6) ** 2))
    v = np.sqrt(v2)
    clock = np.r_[0, np.cumsum(np.diff(s) / ((v[1:] + v[:-1]) / 2))]
    t = np.arange(0, clock[-1], 1 / RATE)
    d = np.interp(t, clock, s)
    angle = 2 * np.pi * d / LENGTH
    radius = LENGTH / (2 * np.pi)

    def sampled(values, size=0.0):
        return np.interp(d, s, values) + rng.normal(0, noise * size, len(d))

    return pd.DataFrame({
        "Speed": sampled(v, 0.05), "LapDistPct": d / LENGTH,
        "Lat": np.degrees(radius * np.sin(angle) / 6_371_000), "Lon": np.degrees(radius * np.cos(angle) / 6_371_000),
        "Brake": sampled(brake, 0.005).clip(0, 1), "Throttle": sampled(throttle, 0.005).clip(0, 1),
        "SteeringWheelAngle": sampled(steer, 0.01), "PositionType": 3,
    })


def varied(laps: int = 12, seed: int = 0) -> tuple[list[list[dict]], list[pd.DataFrame]]:
    """Laps by a driver who is not quite repeatable: what they did, and the files."""
    rng = np.random.default_rng(seed)
    driven = []
    for _ in range(laps):
        lap = []
        for c in BEST:
            wide = 2.0 if c["apex"] == 2200 else 1.0  # least repeatable in the last corner
            lap.append(c | {"brake": c["brake"] + rng.normal(0, 3 * wide), "slowest": c["slowest"] + rng.normal(0, 0.4 * wide),
                            "pickup": max(c["pickup"] + rng.normal(0, 3 * wide), 1),
                            "corrections": [5] if rng.random() < 0.3 else []})
        driven.append(lap)
    return driven, [lap_file(lap, 1.0, seed + i) for i, lap in enumerate(driven)]
