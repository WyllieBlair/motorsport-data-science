"""Tests every saved driver from learn.py and keeps six of its attempts for the page.

Each test starts at rest on the start line and lasts two laps, so the second is a flying lap. Here the driver does what it thinks best, without the random trying it learns by.
The first driver's attempts go on the page, chosen by one rule, so that none is picked for its looks: no practice, the first save, the last before it managed a whole lap,
the first that managed two, the one half way from there to the end, and the end.
Writes docs/race-engineer/learner.json and results/driver.json. Takes about a minute. Run: python projects/38-race-engineer/driver/stages.py
"""

import json
from pathlib import Path

import numpy as np
import torch
from cars import LONG, ROAD, SEEN, START, Cars
from scipy.interpolate import CubicSpline
from torch import nn

HERE = Path(__file__).parent
TICK, KEEP = 0.05, 0.1  # seconds between decisions, and between the moments kept for the page
N = len(ROAD["middle"])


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
    return {"path": np.array(path), "times": laps, "laps": np.diff([0, *laps]).round(3).tolist(), "end": int(cars.ended[0])}


def kept(try_: dict) -> dict:
    """The flying lap, or everything up to where it ended, as whole numbers ten times a second."""
    path, flying = try_["path"], len(try_["times"]) == 2
    path = path.copy()
    jump = np.diff(path[:, 0], prepend=path[0, 0])
    path[:, 0] += N * np.cumsum(jump < -N / 2)  # places keep counting past the end of the lap
    begin, end = try_["times"] if flying else (0, (len(path) - 1) * TICK)
    when = np.append(np.arange(0, end - begin, KEEP), end - begin)
    smooth = CubicSpline(np.arange(len(path)) * TICK, path[:, [0, 1, 2, 3, 5]])(begin + when)
    smooth[:, 0] -= N * (smooth[0, 0] // N)
    pedal = np.interp(begin + when, np.arange(len(path)) * TICK, path[:, 6])
    scaled = {k: np.rint(v).astype(int).tolist() for k, v in zip(
        ("place", "left", "turn", "speed", "steer", "pedal"), (*(smooth * [100, 100, 1000, 10, 1000]).T, 100 * pedal), strict=True)}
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
    (HERE / "../../../docs/race-engineer/learner.json").write_text(json.dumps({"every": KEEP, "hours": hours, "laps": history, "minutes": report["minutes"], "steady": [report[s]["still_going_of_100"] for s in ("1", "2")], "stages": stages}, separators=(",", ":")) + "\n")
    (HERE / "../results/driver.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))
    print([(s["hours"], s["end"], s["metres"], s["seconds"]) for s in stages])


if __name__ == "__main__":
    main()
