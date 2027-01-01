"""Tests every saved driver from learn.py and keeps six of its attempts for the page.

Each test starts at rest on the start line and lasts two laps, so the second is a flying lap. Here the driver does what it thinks best, without the random trying it learns by.
The first driver's attempts go on the page, chosen by one rule, so that none is picked for its looks: no practice, the first save, the last before it managed a whole lap,
the first that managed two, the one half way from there to the end, and the end.
When an attempt ends in a mistake, the driver lets go and brakes as hard as it can, and the same sums carry the car on until it rests or meets a barrier.
Writes docs/race-engineer/learner.json and results/driver.json. Takes about a minute. Run: python projects/38-race-engineer/driver/stages.py
"""

import json
from pathlib import Path

import numpy as np
import torch
from cars import LONG, ROAD, SEEN, START, Cars
from PIL import Image
from scipy.interpolate import CubicSpline
from torch import nn

HERE = Path(__file__).parent
TICK, KEEP = 0.05, 0.1  # seconds between decisions, and between the moments kept for the page
N = len(ROAD["middle"])
PAGE = HERE / "../../../docs/race-engineer"
GROUND, CORNER, CELL = np.asarray(Image.open(PAGE / "ground.webp").convert("RGB")).astype(float), (-337, -634), 0.5  # as in ground.py: one picture square is half a metre, north at the top
GRASS = 0.5  # assumed: the share of the road's grip that grass gives a slick tyre
WALLS = [np.array(b).reshape(-1, 3)[:, :2] / 10 for b in json.loads((PAGE / "barriers.json").read_text())["barriers"]]
WALLS = np.concatenate([np.stack([b[:-1], b[1:]], 1) for b in WALLS])  # every straight piece, as its two ends


def load(path: Path) -> tuple[nn.Sequential, torch.Tensor, float]:
    saved = torch.load(path, weights_only=True)
    driver = nn.Sequential(nn.Linear(SEEN, 64), nn.Tanh(), nn.Linear(64, 64), nn.Tanh(), nn.Linear(64, 2))
    driver.load_state_dict(saved["driver"])
    return driver, saved["spread"], saved["hours"]


def attempt(driver: nn.Sequential, spread: torch.Tensor | None = None) -> dict:
    """Two laps from rest, or less if it goes off. With `spread` it also tries things at random, as in practice."""
    cars, laps, path = Cars(1), [], []
    cars.place(0, START, 0, 0, 0)
    cars.look()
    path.append(cars.tell())
    torch.manual_seed(0)
    for _ in range(int(240 / TICK)):
        with torch.no_grad():
            act = driver(torch.from_numpy(cars.seen))
        cars.run((act if spread is None else act + spread.exp() * torch.randn_like(act)).numpy())
        path.append(cars.tell())
        if path[-1][7] >= LONG * (len(laps) + 1):  # over the line: when, between the two moments
            before, after = path[-2][7], path[-1][7]
            laps.append((len(path) - 2 + (LONG * (len(laps) + 1) - before) / (after - before)) * TICK)
        if len(laps) == 2 or cars.ended[0]:
            break
    left = [] if len(laps) == 2 or cars.ended[0] not in (1, 2) else slide(cars)
    return {"path": np.array(path), "slide": left, "times": laps, "laps": np.diff([0, *laps]).round(3).tolist(), "end": int(cars.ended[0])}


def slide(cars: Cars) -> list:
    """Where the car goes after a mistake, 20 times a second, until it rests or a corner of it meets a barrier."""
    out = []
    for _ in range(int(15 / TICK)):
        now = cars.tell()
        x, y, yaw, speed = *now[11:14], np.hypot(now[3], now[4])
        out.append([x, y, yaw, speed])
        body = np.array([[a * np.cos(yaw) - b * np.sin(yaw), a * np.sin(yaw) + b * np.cos(yaw)] for a, b in ((2.7, 0.95), (2.7, -0.95), (-2.6, -0.95), (-2.6, 0.95))]) + [x, y]
        if speed < 0.3 or crosses(np.stack([body, np.roll(body, -1, 0)], 1)):
            break
        red, green, blue = GROUND[int(np.clip(len(GROUND) - 1 - (y - CORNER[1]) / CELL, 0, len(GROUND) - 1)), int(np.clip((x - CORNER[0]) / CELL, 0, GROUND.shape[1] - 1))]
        cars.slide(0, -1, GRASS if green > 1.1 * red and red > 1.3 * blue else 1)
    return out


def crosses(sides: np.ndarray) -> bool:
    side = lambda a, b, p: np.sign((b[..., 0] - a[..., 0]) * (p[..., 1] - a[..., 1]) - (b[..., 1] - a[..., 1]) * (p[..., 0] - a[..., 0]))  # noqa: E731
    a, b, c, d = sides[:, None, 0], sides[:, None, 1], WALLS[None, :, 0], WALLS[None, :, 1]
    return bool(((side(a, b, c) != side(a, b, d)) & (side(c, d, a) != side(c, d, b))).any())


def kept(try_: dict) -> dict:
    """The flying lap, or everything up to where it ended, as whole numbers ten times a second."""
    path, flying = try_["path"], len(try_["times"]) == 2
    path = path.copy()
    jump = np.diff(path[:, 0], prepend=path[0, 0])
    path[:, 0] += N * np.cumsum(jump < -N / 2)  # places keep counting past the end of the lap
    begin, end = try_["times"] if flying else (0, (len(path) - 1) * TICK)
    when = np.append(np.arange(0, end - begin, KEEP), end - begin)
    smooth = CubicSpline(np.arange(len(path)) * TICK, path[:, [0, 1, 2, 3, 5, 11, 12, 13]])(begin + when)
    smooth[:, 0] -= N * (smooth[0, 0] // N)
    pedal = np.interp(begin + when, np.arange(len(path)) * TICK, path[:, 6])
    scaled = {k: np.rint(v).astype(int).tolist() for k, v in zip(
        ("place", "left", "turn", "speed", "steer", "x", "y", "yaw", "pedal"), (*(smooth * [1000, 1000, 10000, 100, 1000, 1000, 1000, 10000]).T, 100 * pedal), strict=True)}
    speed = np.maximum(path[:, 3], 3)
    for name, column in (("front", 9), ("rear", 10)):  # how much faster or slower than the road the wheels go round, in percent
        scaled[name] = np.rint(np.interp(begin + when, np.arange(len(path)) * TICK, 100 * np.clip((path[:, column] - path[:, 3]) / speed, -1, 1))).astype(int).tolist()
    if try_["slide"]:
        scaled["slide"] = {k: np.rint(v).astype(int).tolist() for k, v in zip(("x", "y", "yaw", "speed"), (np.array(try_["slide"])[::2] * [100, 100, 1000, 100]).T, strict=True)}
        scaled["wall"] = bool(try_["slide"][-1][3] > 0.3)
    return {"seconds": round(end - begin, 3), "end": "lap" if flying else {1: "off", 2: "spun"}.get(try_["end"], "stopped"), "metres": round(float(path[-1, 7])), **scaled}


def steady(driver: nn.Sequential, count: int = 100, minutes: float = 5) -> int:
    """How many of `count` cars, started at random places, are still on the track after `minutes`."""
    rng, cars, going = np.random.default_rng(7), Cars(count), np.ones(count, bool)
    for i in range(count):
        cars.place(i, rng.uniform(0, LONG), rng.uniform(-3, 3), 0, 20)
    cars.look()
    for _ in range(int(minutes * 60 / TICK)):
        with torch.no_grad():
            cars.run(driver(torch.from_numpy(cars.seen)).numpy())
        going &= cars.ended == 0
    return int(going.sum())


def main() -> None:
    torch.set_num_threads(1)
    history, report = [], {}
    for seed in ("1", "2"):
        files = sorted((HERE / "../data/driver" / seed).glob("*.pt"))
        saves, taken = [load(f) for f in files], files[-1].stat().st_mtime - files[0].stat().st_mtime  # seconds
        tries = [attempt(s[0]) for s in saves]
        laps = [t["laps"][1] if len(t["laps"]) == 2 else None for t in tries]
        first = next(i for i, lap in enumerate(laps) if lap)
        report[seed] = {"hours_to_two_laps": round(saves[first][2], 1), "first_lap": laps[first], "last_lap": laps[-1], "best_lap": min(x for x in laps if x), "went_off_later": sum(x is None for x in laps[first:]), "still_going_of_100": steady(saves[-1][0])}
        history.append(laps)
        if seed == "1":
            hours = [round(s[2], 1) for s in saves]
            half = next(i for i in range((first + len(saves) - 1) // 2, len(saves)) if laps[i])
            whole = next(i for i, t in enumerate(tries) if t["laps"])
            stages = [{"hours": 0, **kept(attempt(saves[0][0], saves[0][1]))}] + [{"hours": hours[i], **kept(tries[i])} for i in (1, whole - 1, first, half, len(saves) - 1)]
    report.update(minutes=5 * round(taken / 300), hours=hours[-1], decisions=round(hours[-1] * 3600 / TICK), computed_lap=round(ROAD["lap"], 3))
    (PAGE / "learner.json").write_text(json.dumps({"every": KEEP, "hours": hours, "laps": history, "minutes": report["minutes"], "steady": [report[s]["still_going_of_100"] for s in ("1", "2")], "stages": stages}, separators=(",", ":")) + "\n")
    (HERE / "../results/driver.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))
    print([(s["hours"], s["end"], s["metres"], s["seconds"]) for s in stages])


if __name__ == "__main__":
    main()
