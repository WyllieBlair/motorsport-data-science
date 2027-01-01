"""Choose each method's alarm limit on 45 bearings, test once on 18 others, and save the results.

python projects/37-failing-parts/run.py --choose   # about 10 minutes on four cores
python projects/37-failing-parts/run.py --test     # about 4 minutes, with the limits chosen above
"""

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")  # one core for each network, because several run side by side
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

from racelab import vibration as vb

HERE = Path(__file__).parent
DATA, RESULTS = HERE.parents[1] / "data" / "vibration", HERE / "results"
# Set before any score was worked out: three rigs and every other Paderborn bearing to learn from, the rest to test on.
LEARN_RIGS = {"FEMTO", "XJTU", "IMS"}
LEARN_MORE = {"B01", "B02", "B04", "B06", "B08", "B10", "B12", "B14", "B16"}
SEEDS, FOLDS = 3, 5
LIMITS = {"level": np.arange(2, 16, 0.5), "distance": np.arange(1.5, 6, 0.1), "rebuild": np.arange(1, 5, 0.1),
          "forecast": np.arange(1, 5, 0.1), "failures": np.arange(0, 8, 0.25)}
NETWORKS = ["rebuild", "forecast", "failures"]
COUNTED = ["useful", "early", "late"]


@cache
def bearings() -> dict[str, vb.Bearing]:
    return vb.load(DATA)


def learning() -> list[str]:
    return [name for name, b in bearings().items() if b.rig in LEARN_RIGS or name in LEARN_MORE]


def watch(job) -> tuple[str, dict[str, np.ndarray]]:
    """Train one network on some bearings and score others."""
    import torch

    from racelab.vibration_model import Seen, Watcher

    torch.set_num_threads(1)
    kind, learn, score, seed = job
    watcher = Watcher(kind, [Seen(bearings()[n]) for n in learn], seed)
    return kind, {n: watcher.score(Seen(bearings()[n])) for n in score}


def scores(jobs, names) -> dict[str, dict[str, np.ndarray]]:
    """Every method's score for every recording. A network's is the average of three trained from different starts."""
    found = {"level": {n: vb.level_score(bearings()[n]) for n in names},
             "distance": {n: vb.distance_score(vb.from_new(bearings()[n])) for n in names}}
    with ProcessPoolExecutor(4) as pool:
        for kind, part in pool.map(watch, jobs):
            for n, s in part.items():
                found.setdefault(kind, {}).setdefault(n, []).append(s)
    return {k: {n: np.mean(s, 0) if isinstance(s, list) else s for n, s in v.items()} for k, v in found.items()}


def judge(score, limit) -> pd.DataFrame:
    rows = []
    for name, s in score.items():
        b = bearings()[name]
        at = vb.alarm(s, limit, b.new)
        rows.append({"bearing": name, "rig": b.rig, "recordings": len(b), "hours": b.minutes[-1] / 60,
                     "verdict": vb.verdict(at, len(b)), "life_used": np.nan if at is None else at / len(b),
                     "minutes_left": np.nan if at is None else b.minutes[-1] - b.minutes[at]})
    return pd.DataFrame(rows)


def choose():
    names = learning()
    folds = [names[i::FOLDS] for i in range(FOLDS)]
    jobs = [(kind, [n for n in names if n not in held], held, seed)
            for kind in NETWORKS for seed in range(SEEDS) for held in folds]
    rows = []
    for method, score in scores(jobs, names).items():
        for limit in LIMITS[method]:
            counts = judge(score, limit).verdict.value_counts().reindex(COUNTED, fill_value=0)
            rows.append({"method": method, "limit": round(float(limit), 2), **counts})
    table = pd.DataFrame(rows)
    table.to_csv(RESULTS / "limits.csv", index=False)
    # An early alarm throws away a good part and some trust in the system, so each one cancels a useful alarm.
    table["worth"] = table.useful - table.early
    best = table.sort_values(["worth", "useful", "limit"], ascending=[False, False, True]).groupby("method", sort=False).head(1)
    best.drop(columns="worth").to_csv(RESULTS / "chosen.csv", index=False)
    print(best.to_string(index=False))


def test():
    limits = pd.read_csv(RESULTS / "chosen.csv").set_index("method").limit
    names = [n for n in bearings() if n not in learning()]
    found = scores([(kind, learning(), names, seed) for kind in NETWORKS for seed in range(SEEDS)], names)
    parts = [judge(found[m], limits[m]).assign(method=m) for m in limits.index]
    parts.append(judge(found["level"], 3).assign(method="usual rule"))  # the common three-deviation limit, for reference
    table = pd.concat(parts)
    table.round(4).to_csv(RESULTS / "test.csv", index=False)
    np.savez_compressed(DATA / "test-scores.npz", **{f"{m} {n}": s for m, v in found.items() for n, s in v.items()})
    print(table.groupby(["method", "verdict"]).size().unstack(fill_value=0).to_string())


if __name__ == "__main__":
    ask = argparse.ArgumentParser()
    ask.add_argument("--choose", action="store_true")
    ask.add_argument("--test", action="store_true")
    asked = ask.parse_args()
    RESULTS.mkdir(exist_ok=True)
    if asked.choose:
        choose()
    if asked.test:
        test()
