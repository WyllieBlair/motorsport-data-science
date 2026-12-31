"""What does a pit stop cost in the model's races, and is it cheaper behind a safety car, as in real ones?

    python stop_cost.py --name final --years 2025 2026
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


def costs(seconds, event):
    """Time lost to the rest of the field over the lap into the pits and the lap out, with whether the field was slow."""
    slow, rows = field_slow(seconds), []
    for i, t, c in np.argwhere(event == PIT):
        if not 2 < t < seconds.shape[1] - 2 or not np.isfinite(seconds[i, t:t + 2, c]).all():
            continue
        laps = [seconds[i, k][(event[i, k] != PIT) & (event[i, k - 1] != PIT) & np.isfinite(seconds[i, k])] for k in (t, t + 1)]
        if min(map(len, laps)) >= 3:
            rows.append((seconds[i, t:t + 2, c].sum() - sum(np.median(x) for x in laps), slow[i, t] and slow[i, t + 1], slow[i, t - 1:t + 2].any()))
    return rows


def one(job):
    path, race, copies = job
    torch.set_num_threads(1)
    model, kept = um.load(path)
    played = um.simulate(model, race, um.circuit_id(kept["circuits"], race.circuit), 1, copies, keep=KEEP[0], leader_keep=KEEP[1])
    return [(race.year, race.name, race.circuit, kind, *row) for kind, rows in
            (("Simulated", costs(played["seconds"], played["event"])), ("Real", costs(race.seconds[None], race.event[None]))) for row in rows]


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--name", required=True)
    ask.add_argument("--years", type=int, nargs="+", default=[2023, 2024])
    ask.add_argument("--copies", type=int, default=20)
    ask.add_argument("--save")
    a = ask.parse_args()
    db = sqlite3.connect(Path(unfold.__file__).parents[2] / "data" / "f1.sqlite")
    races = [r for r in unfold.load(db, min(a.years), max(a.years)) if r.year in a.years]
    with Pool(4) as pool:
        rows = sum(pool.map(one, [(HERE / "data" / f"{a.name}.pt", r, a.copies) for r in races], chunksize=1), [])
    table = pd.DataFrame(rows, columns=["Year", "Race", "Circuit", "Kind", "Seconds", "Slow", "NearSlow"])
    table["Field"] = np.select([table["Slow"], ~table["NearSlow"]], ["Slowed", "Racing"], "Changing")
    print(table.groupby(["Kind", "Field"])["Seconds"].describe()[["count", "25%", "50%", "75%"]].round(1))
    green = table[table["Field"] == "Racing"].groupby(["Year", "Race", "Kind"])["Seconds"].median().unstack().dropna()
    print("races", len(green), "correlation", round(green.corr().iloc[0, 1], 2), "typical miss", round((green["Real"] - green["Simulated"]).abs().median(), 2))
    if a.save:
        green.round(2).to_csv(HERE / "results" / f"{a.save}.csv")
        table.groupby(["Kind", "Field"])["Seconds"].describe()[["count", "25%", "50%", "75%"]].round(2).to_csv(HERE / "results" / f"{a.save}-summary.csv")


if __name__ == "__main__":
    main()
