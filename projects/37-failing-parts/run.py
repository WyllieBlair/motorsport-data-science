"""Choose each method's alarm limit on 45 bearings, test once on 18 others, and save the results.

python projects/37-failing-parts/run.py --choose   # about 4 minutes on four cores
python projects/37-failing-parts/run.py --test     # about 2 minutes, with the limits chosen above
python projects/37-failing-parts/run.py --page     # the interactive page's data, after --test
python projects/37-failing-parts/run.py --charts   # redraw from saved results
"""

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")  # one core for each network, because several run side by side
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab import charts
from racelab import vibration as vb

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
DATA, RESULTS, PAGE, ASSETS = ROOT / "data" / "vibration", HERE / "results", ROOT / "docs" / "bearing-alarm", ROOT / "docs" / "assets"
# Set before any score was worked out: three rigs and every other Paderborn bearing to learn from, the rest to test on.
LEARN_RIGS = {"FEMTO", "XJTU", "IMS"}
LEARN_MORE = {"B01", "B02", "B04", "B06", "B08", "B10", "B12", "B14", "B16"}
SEEDS, FOLDS = 3, 5
LIMITS = {"level": np.arange(2, 16, 0.5), "distance": np.arange(1.5, 6, 0.1), "rebuild": np.arange(1, 5, 0.1),
          "forecast": np.arange(1, 5, 0.1), "failures": np.arange(0, 8, 0.25)}
NETWORKS = ["rebuild", "forecast", "failures"]
ON_PAGE = ["level", "distance", "rebuild"]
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
    found = {k: {n: np.mean(s, 0) if isinstance(s, list) else s for n, s in v.items()} for k, v in found.items()}
    for method, every in found.items():
        for name, s in every.items():
            assert np.isfinite(s).all() and s.std() > 0, f"{method} can't see {name}"  # an alarm that can't see stays silent
    return found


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


def page():
    """For each test bearing: a thinned line to draw, and every new high of its score, which is where an alarm can sound."""
    saved, limits = np.load(DATA / "test-scores.npz"), pd.read_csv(RESULTS / "chosen.csv").set_index("method").limit
    out = {"limits": {m: limits[m] for m in ON_PAGE}, "bearings": []}
    for name in (n for n in bearings() if n not in learning()):
        b, methods = bearings()[name], {}
        for m in ON_PAGE:
            line = vb.smooth(saved[f"{m} {name}"])
            held = pd.Series(line).rolling(vb.IN_A_ROW).min().to_numpy().copy()  # over the limit five times in a row
            held[: b.new + vb.IN_A_ROW - 1] = -np.inf
            highest = np.maximum.accumulate(held)
            new_high = np.flatnonzero(np.diff(highest, prepend=-np.inf) > 0)
            cells = np.array_split(line, min(len(line), 360))
            methods[m] = {"line": [round(float(np.median(c)), 2) for c in cells],
                          "highs": [[int(i), round(float(held[i]), 5), round(float(b.minutes[-1] - b.minutes[i]), 1)] for i in new_high]}
        speed = b.turning[:, 0]
        out["bearings"].append({"name": name, "rig": b.rig, "hours": round(float(b.minutes[-1] / 60), 1), "recordings": len(b),
                                "new": b.new, "speed": sorted({round(float(s), -1) for s in np.percentile(speed, [1, 99])}), "methods": methods})
    PAGE.mkdir(exist_ok=True)
    (PAGE / "bearings.json").write_text(json.dumps(out, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def plot_lives(table):
    """Each test bearing's life as a line, with a mark where each method's alarm sounded."""
    rows = table[table.method == "level"].sort_values(["rig", "hours"], ascending=[False, True]).bearing.tolist()
    fig, ax = plt.subplots(figsize=(9, 6.6), layout="constrained")
    for y, name in enumerate(rows):
        ax.plot([0, 100], [y, y], color=charts.GRID, lw=5, solid_capstyle="butt", zorder=1)
        part = table[table.bearing == name].set_index("method").life_used * 100
        for method, colour, size, up in (("level", charts.DARK, 75, 0.17), ("rebuild", charts.BLUE, 75, -0.17)):
            at = part[method]
            if np.isfinite(at):
                ax.scatter(at, y + up, color=colour, s=size, marker="v" if up > 0 else "^", zorder=3, lw=0)
    missed = table[table.method.isin(["level", "rebuild"])].groupby("bearing").life_used.apply(lambda s: s.isna().all())
    for y, name in enumerate(rows):
        if missed[name]:
            ax.text(50, y, " neither alarm sounded ", ha="center", va="center", fontsize=10, color=charts.INK, backgroundcolor=charts.PAPER, zorder=4)
    rigs = table.drop_duplicates("bearing").set_index("bearing").rig
    ax.set_yticks(range(len(rows)), [f"{rigs[n]} {n.split('-')[-1]}" for n in rows], fontsize=10)
    ax.axvline(50, color=charts.MUTED, lw=1, ls=(0, (4, 4)), zorder=0)
    ax.set(xlim=(-1, 101), ylim=(-0.7, len(rows) - 0.3), xlabel="Share of the bearing's life used when the alarm sounded (%)")
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)
    for label, colour, mark in (("Simple limit on overall vibration", charts.DARK, "v"), ("LSTM", charts.BLUE, "^")):
        ax.scatter([], [], color=colour, s=75, marker=mark, lw=0, label=label)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=2, frameon=False)
    fig.savefig(ASSETS / "failing-parts.png", dpi=170)
    plt.close(fig)


def plot_limits(table):
    """Raising the limit swaps alarms that come too early for alarms that come too late."""
    fig, ax = plt.subplots(figsize=(8, 4.8), layout="constrained")
    for method, label, colour, style in (("distance", "All measurements together", charts.GREY, "-"), ("level", "Overall vibration", charts.DARK, "-"),
                                         ("rebuild", "LSTM", charts.BLUE, "-")):
        part = table[table.method == method]
        ax.plot(part.early, part.late, style, color=colour, lw=2.5, marker="o", ms=3.5, label=label)
    ax.set(xlabel="Alarms too early, out of 45", ylabel="Alarms too late or missing, out of 45", xlim=(-0.5, 26), ylim=(-0.5, 30))
    ax.grid(alpha=0.7)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=3, frameon=False)
    fig.savefig(ASSETS / "failing-parts-limits.png", dpi=170)
    plt.close(fig)


def plot_beats(table):
    """The damaged bearing swells at exactly the multiple of shaft speed its shape says it should."""
    fig, ax = plt.subplots(figsize=(8, 4.4), layout="constrained")
    outer = vb.fault_orders(19, 3.18, 35.5)["outer"]
    top = table.Failing.max() * 1.15
    for i in (1, 2):
        ax.axvline(i * outer, color=charts.MUTED, lw=1, ls=(0, (4, 4)))
    ax.text(outer + 0.2, top * 0.97, "balls crossing a pit\nin the outer ring", va="top", fontsize=10)
    ax.text(2 * outer + 0.2, top * 0.97, "twice\nthat", va="top", fontsize=10)
    ax.plot(table.order, table.Failing, color=charts.BLUE, lw=1.6, label="Last minutes")
    ax.plot(table.order, table.New, color=charts.DARK, lw=1.6, label="New")
    ax.set(xlim=(0.5, 20), ylim=(0, top), xlabel="Beats for each turn of the shaft", ylabel="Strength of the beat (0.001 g)")
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=2, frameon=False)
    fig.savefig(ASSETS / "failing-parts-beats.png", dpi=170)
    plt.close(fig)


def draw():
    plot_lives(pd.read_csv(RESULTS / "test.csv"))
    plot_limits(pd.read_csv(RESULTS / "limits.csv"))
    plot_beats(pd.read_csv(RESULTS / "beats.csv"))


if __name__ == "__main__":
    ask = argparse.ArgumentParser()
    for part in ("choose", "test", "page", "charts"):
        ask.add_argument(f"--{part}", action="store_true")
    asked = ask.parse_args()
    RESULTS.mkdir(exist_ok=True)
    if asked.choose:
        choose()
    if asked.test:
        test()
    if asked.page:
        page()
    if asked.charts:
        draw()
