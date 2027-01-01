"""A test on wings nobody had simulated: lock in the predictions, run the simulations, then score once.

  python projects/34-aero-setup-model/fresh.py predict                       # choose 100 wings and write down the predictions
  python projects/34-aero-setup-model/fresh.py simulate <groundeffect-ml>    # run them (about 75 minutes on four cores)
  python projects/34-aero-setup-model/fresh.py score                         # compare the two

`simulate` uses groundeffect-ml's own pipeline unchanged, so it needs a copy of that repository, gmsh and Docker.
"""

import csv
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import qmc

import run
from racelab import aero

PREDICTED, SIMULATED = run.RESULTS / "fresh-predictions.csv", run.RESULTS / "fresh-simulations.csv"
LOW, HIGH = np.array([0.08, 0, 0.02, 0.09]), np.array([0.60, 8, 0.06, 0.15])  # the range of the learning wings


def spread(pool, count, heights, seed, cut=None):
    """Wings spread evenly through the range at these heights. With `cut`, only ones the tool would answer for."""
    low, high = LOW.copy(), HIGH.copy()
    low[0], high[0] = np.log(heights)
    x = low + qmc.LatinHypercube(d=4, seed=seed).random(count * (4 if cut else 1)) * (high - low)
    x[:, 0] = np.exp(x[:, 0])
    table = run.made_up(pool, x)
    return table[table.theory_ideal < cut].head(count) if cut else table


def predict(pool):
    t = run.wings()
    learn = t[(t.status == "ok") & (t.split == "train")]
    cut = aero.breaking_point(t[t.split == "train"].theory_ideal, t[t.split == "train"].status == "ok")
    pairs = pd.read_csv(run.RESULTS / "same-downforce.csv")[aero.INPUTS]
    groups = {"ordinary": spread(pool, 40, (0.08, 0.60), 2027), "close": spread(pool, 30, (0.08, 0.12), 2028, cut), "below": spread(pool, 20, (0.06, 0.08), 2029, cut),
              "same downforce": run.made_up(pool, pd.concat([pairs.assign(h_c=h) for h in (0.20, 0.30)]).to_numpy())}
    table = pd.concat([g.assign(group=name) for name, g in groups.items()], ignore_index=True)
    assert len(table) == 100, table.group.value_counts()
    table.insert(0, "case_id", [f"fresh_{i:03d}" for i in range(len(table))])
    table["steady"] = table.theory_ideal < cut
    for start in run.STARTS:
        guess = run.ask_wing(run.fit_wing(learn, start), table)
        table = table.assign(**{f"{start}_{k}": v for k, v in guess.items()})
    table.to_csv(PREDICTED, index=False, float_format="%.10g")
    print(table.groupby("group").agg({"h_c": ["min", "max", "size"], "steady": "sum"}))


def simulate(source: str, out: str):
    sys.path.insert(0, str(Path(source) / "src"))
    from groundeffect.geometry import WingDesign
    from groundeffect.pipeline import run_batch

    table = pd.read_csv(PREDICTED).sample(frac=1, random_state=0)  # mixed up, so an early stop is still a fair sample
    designs = [(r.case_id, WingDesign(r.h_c, r.alpha_deg, r.camber, r.thickness)) for r in table.itertuples()]
    done = run_batch(designs, Path(out), workers=4, keep_fields=False, on_result=lambda r: print(r.case_id, r.status, r.wall_time_s, r.message[-200:], flush=True))
    with SIMULATED.open("w", newline="") as file:
        rows = csv.writer(file, lineterminator="\n")
        rows.writerow(["case_id", "status", "cl_down", "cd", "cl_rel_std", "iterations", "mesh_ok"])
        rows.writerows([r.case_id, r.status, f"{r.cl_down:.6g}", f"{r.cd:.6g}", f"{r.cl_rel_std:.3g}", r.iterations, r.mesh_ok] for r in done)


def score():
    both = pd.read_csv(PREDICTED).merge(pd.read_csv(SIMULATED), on="case_id")
    rows = []
    for name, part in both.groupby("group", sort=False):
        ok = part[(part.status == "ok")]
        for start in run.STARTS:
            row = {"group": name, "start": start, "wings": len(part), "settled": len(ok)}
            for force, truth in (("cl", ok.cl_down), ("cd", ok.cd)):
                miss = np.abs(ok[f"{start}_{force}"] - truth)
                row |= {f"{force}_error": (miss / truth).mean() * 100, f"{force}_worst": (miss / truth).max() * 100, f"{force}_in_2sd": int((miss < 2 * ok[f"{start}_{force}_sd"]).sum())}
            rows.append(row)
    table = pd.DataFrame(rows)
    table.to_csv(run.RESULTS / "fresh-tests.csv", index=False, float_format="%.4g")
    ok = both[both.status == "ok"]
    i, j = np.triu_indices(len(ok), 1)
    ranks = []
    for name, guess, truth in (("downforce", ok.friction_cl.to_numpy(), ok.cl_down.to_numpy()), ("drag", ok.friction_cd.to_numpy(), ok.cd.to_numpy())):
        gap, wrong = np.abs(truth[i] / truth[j] - 1), np.sign(guess[i] - guess[j]) != np.sign(truth[i] - truth[j])
        ranks += [{"of": name, "differ_by_at_least": least, "pairs": int((gap >= least).sum()), "wrong_way_round": int((wrong & (gap >= least)).sum())} for least in (0, 0.01)]
    pd.DataFrame(ranks).to_csv(run.RESULTS / "fresh-which-is-better.csv", index=False)
    print(table.to_string(), "\n", both.groupby(["group", "steady", "status"]).size())


if __name__ == "__main__":
    if sys.argv[1] == "predict":
        with Pool() as pool:
            predict(pool)
    elif sys.argv[1] == "simulate":
        simulate(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else str(run.DATA / "fresh"))
    else:
        score()
