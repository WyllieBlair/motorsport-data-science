"""Where would a stop put the car? Asks the model just before each real green flag stop, and checks a lap after it.

    python stop_test.py --name final --years 2025 2026
"""

import argparse
import sqlite3
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from evaluate import KEEP, field_slow
from racelab import unfold, unfold_model as um
from racelab.unfold import PIT

HERE = Path(__file__).parent
FIRST, LAST = 3, 3  # stops this close to the start or the flag are left out


def order_after(race, lap):
    """Places after a lap, for cars that finished it."""
    seconds = race.seconds[:lap]
    total = np.where(np.isfinite(seconds[-1]), seconds.sum(0), np.inf)
    return np.where(np.isfinite(total), np.argsort(np.argsort(total, kind="stable"), kind="stable") + 1, 0)


def one(job):
    paths, race, copies = job
    torch.set_num_threads(1)
    models = [um.load(p) for p in paths]
    slow = field_slow(race.seconds[None])[0]
    rows = []
    for lap in range(FIRST, race.laps - LAST):
        cars = np.flatnonzero(race.event[lap - 1] == PIT)
        cars = [c for c in cars if lap + 1 <= race.laps and np.isfinite(race.seconds[lap, c]) and not slow[max(0, lap - 2):lap + 1].any()]
        for c in cars:
            # Each car is asked about alone: its rivals' stops on the same lap are for the model to guess.
            parts = [um.simulate(m, race, um.circuit_id(kept["circuits"], race.circuit), lap - 1, copies // len(models), i, {c: lap}, lap + 1, *KEEP)
                     for i, (m, kept) in enumerate(models)]
            places = np.concatenate([p["place"][:, c] for p in parts])
            loss = np.concatenate([p["seconds"][:, lap - 1:lap + 1, c].sum(1) for p in parts])
            rows.append({"Year": race.year, "RaceId": race.race_id, "Race": race.name, "Lap": lap, "Driver": race.drivers[c], "Before": order_after(race, lap - 1)[c],
                         "Forecast": np.median(places), "Low": np.quantile(places, 0.1), "High": np.quantile(places, 0.9),
                         "Actual": order_after(race, lap + 1)[c], "Seconds": np.nanmedian(loss), "ActualSeconds": race.seconds[lap - 1:lap + 1, c].sum()})
    return rows


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--name", nargs="+", required=True)
    ask.add_argument("--years", type=int, nargs="+", default=[2023, 2024])
    ask.add_argument("--copies", type=int, default=40)
    ask.add_argument("--every", type=int, default=1)
    ask.add_argument("--save")
    a = ask.parse_args()
    db = sqlite3.connect(Path(unfold.__file__).parents[2] / "data" / "f1.sqlite")
    races = [r for r in unfold.load(db, min(a.years), max(a.years)) if r.year in a.years][::a.every]
    with Pool(4) as pool:
        table = pd.DataFrame(sum(pool.map(one, [([HERE / "data" / f"{n}.pt" for n in a.name], r, a.copies) for r in races], chunksize=1), []))
    usual = np.median(table["Actual"] - table["Before"])
    print(len(table), "stops. Places out:", round((table["Forecast"] - table["Actual"]).abs().mean(), 2),
          "| usual drop:", round((table["Before"] + usual - table["Actual"]).abs().mean(), 2),
          "| in range:", round(table["Actual"].between(table["Low"], table["High"]).mean(), 3),
          "| seconds out:", round((table["Seconds"] - table["ActualSeconds"]).abs().median(), 2),
          "| lean:", round((table["Seconds"] - table["ActualSeconds"]).median(), 2))
    if a.save:
        table.round(3).to_csv(HERE / "results" / f"{a.save}.csv", index=False)


if __name__ == "__main__":
    main()
