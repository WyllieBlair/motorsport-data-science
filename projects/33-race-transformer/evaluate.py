"""Play real races on from part way through, many times, and score the futures against what happened.

    python evaluate.py --name since1996 --years 2023 2024
"""

import argparse
import sqlite3
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from racelab import unfold, unfold_model as um
from racelab.unfold import OUT, PIT

HERE = Path(__file__).parent
SHARES = (0, 0.25, 0.5, 0.75)
KEEP = (0.95, 0.99)  # chosen on 2023 and 2024
SLOW = 1.12  # the field this much slower than its usual pace counts as slowed by a safety car


def field_slow(seconds):
    """Laps on which the whole field was slow: copies x laps. Lap 1 never counts."""
    with np.errstate(all="ignore"):
        middle = np.nanmedian(seconds, axis=2)
        usual = np.nanpercentile(middle, 30, axis=1, keepdims=True)
        slow = middle > SLOW * usual
    slow[:, 0] = False
    return slow


def one(job):
    path, race, share, copies, keep = job
    torch.set_num_threads(1)
    models = [um.load(p) for p in path]
    start = round(share * race.laps)
    n = copies // len(models)
    parts = [um.simulate(m, race, um.circuit_id(kept["circuits"], race.circuit), start, n, seed=i, keep=keep[0], leader_keep=keep[1])
             for i, (m, kept) in enumerate(models)]
    played = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    real = um.finish(race.seconds[None], race.event[None])
    order = np.argsort(np.argsort(np.where(np.isfinite(race.seconds[start - 1]), np.nansum(race.seconds[:start], 0), np.inf),
                                  kind="stable")) + 1 if start else np.arange(1, len(race.drivers) + 1)
    soon = (played["event"][:, start:start + 3] == PIT).any(1).mean(0)
    really = (race.event[start:start + 3] == PIT).any(0)
    rows = []
    for c, driver in enumerate(race.drivers):
        if start and not np.isfinite(race.seconds[start - 1, c]):
            continue
        places = played["place"][:, c]
        spread = np.bincount(places, minlength=26)[1:26] / copies
        rows.append({"Year": race.year, "Race": race.name, "RaceId": race.race_id, "Share": share, "Lap": start, "Driver": driver,
                     "Now": order[c], "Actual": real["place"][0, c], "Out": bool(real["out"][0, c]), "Forecast": places.mean(),
                     "Middle": np.median(places), "Low": np.quantile(places, 0.1), "High": np.quantile(places, 0.9),
                     "Win": spread[0], "Podium": spread[:3].sum(), "Points": spread[:10].sum(),
                     "RPS": ((np.cumsum(spread) - (np.arange(1, 26) >= real["place"][0, c])) ** 2).sum(),
                     "OutChance": played["out"][:, c].mean(), "StopSoon": soon[c], "Stopped": bool(really[c]),
                     "Stops": (played["event"][:, start:, c] == PIT).sum(1).mean(), "StopsMade": (race.event[start:, c] == PIT).sum()})
    slow, was = field_slow(played["seconds"])[:, start:], field_slow(race.seconds[None])[:, start:]
    about = {"RaceId": race.race_id, "Share": share, "SlowChance": slow.any(1).mean(), "Slow": bool(was.any()),
             "SlowLaps": slow.sum(1).mean(), "SlowLapsMade": int(was.sum()),
             "Changes": changes(played["seconds"], start), "ChangesMade": changes(race.seconds[None], start)}
    return rows, about


def changes(seconds, start):
    """Places swapped from lap to lap among cars that did not visit the pits lately: how lively the race is."""
    total = np.where(np.isfinite(seconds), np.nancumsum(seconds, 1), np.inf)[:, max(start, 1):]
    order = np.argsort(np.argsort(total, 2, kind="stable"), 2, kind="stable")
    return float((np.abs(np.diff(order, axis=1)).sum(2) / 2).mean()) if total.shape[1] > 1 else 0.0


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--name", nargs="+", required=True, help="one model, or several to share the copies between")
    ask.add_argument("--years", type=int, nargs="+", default=[2023, 2024])
    ask.add_argument("--copies", type=int, default=100)
    ask.add_argument("--every", type=int, default=1)
    ask.add_argument("--keep", type=float, nargs=2, default=KEEP, help="share of the chance to draw lap times from: followers, leader")
    ask.add_argument("--save")
    a = ask.parse_args()
    db = sqlite3.connect(Path(unfold.__file__).parents[2] / "data" / "f1.sqlite")
    races = [r for r in unfold.load(db, min(a.years), max(a.years)) if r.year in a.years][::a.every]
    paths = [HERE / "data" / f"{name}.pt" for name in a.name]
    jobs = [(paths, r, s, a.copies, a.keep) for r in races for s in SHARES]
    with Pool(4) as pool:
        done = pool.map(one, jobs, chunksize=2)
    rows = pd.DataFrame([r for d in done for r in d[0]])
    about = pd.DataFrame([d[1] for d in done])
    print(summary(rows).round(3).to_string())
    print(about.groupby("Share").mean(numeric_only=True).drop(columns="RaceId").round(3).to_string())
    if a.save:
        (HERE / "results").mkdir(exist_ok=True)
        rows.round(4).to_csv(HERE / "results" / f"{a.save}.csv", index=False)
        about.round(4).to_csv(HERE / "results" / f"{a.save}-races.csv", index=False)


def summary(rows):
    def score(x):
        p = x["StopSoon"].clip(0.005, 0.995)
        ended = x[~x["Out"]]
        now = ((x["Now"].to_numpy()[:, None] <= np.arange(1, 26)) * 1.0 - (x["Actual"].to_numpy()[:, None] <= np.arange(1, 26))) ** 2
        return pd.Series({
            "Cars": len(x), "Places": (x["Forecast"] - x["Actual"]).abs().mean(), "PlacesNow": (x["Now"] - x["Actual"]).abs().mean(),
            "Finishers": (ended["Middle"] - ended["Actual"]).abs().mean(), "FinishersNow": (ended["Now"] - ended["Actual"]).abs().mean(),
            "RPS": x["RPS"].mean(), "RPSNow": now.sum(1).mean(), "InRange": x["Actual"].between(x["Low"], x["High"]).mean(),
            "WinBrier": ((x["Win"] - (x["Actual"] == 1)) ** 2).mean(), "WinBrierNow": ((x["Now"] == 1) != (x["Actual"] == 1)).mean(),
            "StopLoss": -np.where(x["Stopped"], np.log(p), np.log(1 - p)).mean(), "StopSaid": p.mean(), "StopReal": x["Stopped"].mean(),
            "Stops": x["Stops"].mean(), "StopsMade": x["StopsMade"].mean(), "OutSaid": x["OutChance"].mean(), "OutReal": x["Out"].mean()})
    return pd.concat([rows.groupby("Share").apply(score, include_groups=False), score(rows).to_frame("All").T])


if __name__ == "__main__":
    main()
