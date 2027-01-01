"""Fit the wing and car models, test them on shapes they have never seen, and save results, charts and the page's data.

python projects/34-aero-setup-model/run.py            # everything, about four minutes on four cores
python projects/34-aero-setup-model/run.py --charts   # redraw from saved results
"""

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")  # one core for each fit, because several run side by side
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import io
import json
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.linear_model import RidgeCV
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from racelab import aero, charts

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
DATA, RESULTS, PAGE = ROOT / "data" / "aero", HERE / "results", ROOT / "docs" / "aero-setup"
ASSETS = ROOT / "docs" / "assets"
# Pinned to one version, so the numbers can be repeated.
WINGS = "https://raw.githubusercontent.com/danielbruno77/groundeffect-ml/6e0120695956be1fd9840f50f944469478866f96/data/dataset/"
CARS = "https://huggingface.co/datasets/neashton/drivaerml/resolve/main/"
SIZES, REPEATS = [10, 15, 20, 30, 40, 60, 80, 120, 180], 20
# Fitted on one side of each line, tested on the other. Set before running these tests.
BEYOND = {"Closer to the ground": ("h_c", 0.13, "below"), "More camber": ("camber", 0.05, "above"),
          "Steeper angle": ("alpha_deg", 6.0, "above"), "Thicker": ("thickness", 0.135, "above")}
SPLITS = ["super_scarce", "scarce", "medium", "full", "geometry", "high_drag", "low_drag", "rear_separation"]
FORCES = ["cd", "clf", "clr"]
THEORY = [f"theory_{name}" for name in aero.THEORY]
STARTS = ["friction", "ideal", "nothing"]
WHEELBASE = 2786  # mm, of the standard car
SETUP = ["Vehicle_Ride_Height", "Vehicle_Pitch", "Rear_Diffusor_Angle"]


def download(url: str, name: str) -> bytes:
    path = DATA / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=120) as reply:
            path.write_bytes(reply.read())
    return path.read_bytes()


@cache
def wings() -> pd.DataFrame:
    table = pd.read_csv(io.BytesIO(download(WINGS + "cases.csv", "wing-cases.csv")))
    return table.join(pd.read_csv(DATA / "wing-theory.csv"))  # made by work_out_theory


def work_out_theory(pool):
    table = pd.read_csv(io.BytesIO(download(WINGS + "cases.csv", "wing-cases.csv")))
    said = pool.map(aero.theory, table[aero.INPUTS].to_numpy(float), chunksize=8)
    pd.DataFrame(said, columns=THEORY).to_csv(DATA / "wing-theory.csv", index=False)


@cache
def cars() -> pd.DataFrame:
    shape = pd.read_csv(io.BytesIO(download(CARS + "geo_parameters_all.csv", "car-shapes.csv")), skipinitialspace=True)
    force = pd.read_csv(io.BytesIO(download(CARS + "force_mom_constref_all.csv", "car-forces.csv")), skipinitialspace=True)
    shape.columns, force.columns = shape.columns.str.strip(), force.columns.str.strip()
    return shape.merge(force, left_on="Run", right_on="run").set_index("Run")


@cache
def splits() -> dict:
    return json.loads(download(CARS + "splits/manifest.json", "car-splits.json"))


def shape_names() -> list[str]:
    return [c for c in cars().columns if c.startswith(("Vehicle", "Front", "Hood", "Approach", "Wind", "Green", "Back", "Deck", "Rear"))]


def percent(guess, truth) -> float:
    return float(np.mean(np.abs(guess - truth) / truth) * 100)


def fit_wing(rows, start="friction", starts=3):
    return aero.Wing(start).fit(rows[aero.INPUTS].to_numpy(), rows.cl_down.to_numpy(), rows.cd.to_numpy(), rows[THEORY].to_numpy(), starts)


def ask_wing(model, rows):
    return model.predict(rows[aero.INPUTS].to_numpy(), rows[THEORY].to_numpy())


def fit_and_score(job):
    """One wing test: which rows to fit on, which to test on, and what the model starts from."""
    name, fit, test, start, starts = job
    a, b = wings().loc[fit], wings().loc[test]
    p = ask_wing(fit_wing(a, start, starts), b)
    row = {"test": name, "start": start, "fitted_on": len(a), "tested_on": len(b),
           "downforce_error": percent(p["cl"], b.cl_down), "drag_error": percent(p["cd"], b.cd),
           "downforce_worst": float((np.abs(p["cl"] - b.cl_down) / b.cl_down).max() * 100),
           "downforce_in_2sd": float(np.mean(np.abs(p["cl"] - b.cl_down) < 2 * p["cl_sd"])),
           "drag_in_2sd": float(np.mean(np.abs(p["cd"] - b.cd) < 2 * p["cd_sd"]))}
    each = b[["case_id", *aero.INPUTS, "cl_down", "cd", *THEORY]].assign(**{f"model_{k}": v for k, v in p.items()}) if name == "unseen" else None
    return row, each


def choose_runs(job):
    """Pretend no simulation has been run yet. Add four at a time, at random or where the model is least sure, and score each stage."""
    start, chosen, seed = job
    t = wings()
    ok = t.status == "ok"
    pool, test = t[ok & (t.split == "train")], t[ok & (t.split == "test")]
    rng = np.random.default_rng([99, seed])
    have, out = list(rng.choice(pool.index, 8, replace=False)), []
    while True:
        model = fit_wing(pool.loc[have], start, 1)
        out.append({"start": start, "chosen": chosen, "seed": seed, "simulations": len(have), "downforce_error": percent(ask_wing(model, test)["cl"], test.cl_down)})
        if len(have) >= 60:
            return out
        if not chosen:
            have += list(rng.choice(pool.index.difference(have), 4, replace=False))
            continue
        # Assume each pick comes out as the model expects, so that the next pick goes somewhere else.
        known = pool.loc[have]
        for _ in range(4):
            left = pool.drop(index=have)
            p = ask_wing(model, left)
            best = int(np.argmax(p["cl_sd"] / p["cl"]))
            have.append(left.index[best])
            known = pd.concat([known, left.iloc[[best]].assign(cl_down=p["cl"][best], cd=p["cd"][best])])
            model = refit(model, known)


def refit(model, rows):
    """The same settings with more rows, which is quick because nothing is searched for."""
    x, said = rows[aero.INPUTS].to_numpy(), rows[THEORY].to_numpy()
    lift, drag = model._inputs(x, said)
    model.lift = model.lift.with_rows(lift, np.log(rows.cl_down.to_numpy() / model._base(said)))
    model.drag = model.drag.with_rows(drag, np.log(rows.cd.to_numpy()))
    return model


def in_order(guess, truth, least) -> float:
    """How often the model ranks two unseen shapes the right way round, for pairs that differ by at least `least`."""
    i, j = np.triu_indices(len(truth), 1)
    gap = truth[i] - truth[j]
    far = np.abs(gap) >= least
    return float(np.mean(np.sign(guess[i] - guess[j])[far] == np.sign(gap)[far]))


def score_car(job):
    split, force = job
    t, names = cars(), shape_names()
    rows = {part: t.loc[[int(r[4:]) for r in splits()[f"{split}_{part}"]]] for part in ("train", "test")}
    a, b = rows["train"], rows["test"]
    line = make_pipeline(StandardScaler(), RidgeCV(np.logspace(-3, 3, 13))).fit(a[names], a[force]).predict(b[names])
    guess, sd = aero.GP().fit(a[names], a[force], starts=1).predict(b[names])
    miss = lambda p: float(np.mean(np.abs(p - b[force])))
    return {"split": split, "force": force, "fitted_on": len(a), "tested_on": len(b), "average_car": miss(a[force].mean()),
            "straight_line": miss(line), "model": miss(guess), "r2": float(1 - np.sum((guess - b[force]) ** 2) / np.sum((b[force] - b[force].mean()) ** 2)),
            "in_2sd": float(np.mean(np.abs(guess - b[force]) < 2 * sd)),
            "in_order": in_order(guess, b[force].to_numpy(), 0), "in_order_far": in_order(guess, b[force].to_numpy(), 0.01)}


def fit_car(force):
    # Every car except the 50 kept for testing, so the page can show cars the model never saw.
    t, names = cars(), shape_names()
    kept = {int(r[4:]) for r in splits()["full_test"]}
    a = t[~t.index.isin(kept)]
    return force, aero.GP().fit(a[names], a[force], starts=1)


def setup_effects(models) -> pd.DataFrame:
    """What moving one set-up number from its lowest tenth to its highest tenth does, on each of the 484 cars."""
    t, names, out = cars(), shape_names(), []
    for change in SETUP:
        low, high = t[change].quantile([0.1, 0.9])
        for force, model in models.items():
            ends = [model.predict(t[names].assign(**{change: v}))[0] for v in (low, high)]
            shift = ends[1] - ends[0]
            line = make_pipeline(StandardScaler(), RidgeCV(np.logspace(-3, 3, 13))).fit(t[names], t[force])
            slope = line[-1].coef_[names.index(change)] / line[0].scale_[names.index(change)]
            out.append({"change": change, "low": low, "high": high, "force": force, "average": shift.mean(),
                        "least": np.quantile(shift, 0.1), "most": np.quantile(shift, 0.9), "straight_line": slope * (high - low)})
    return pd.DataFrame(out)


def aero_map(models, run) -> pd.DataFrame:
    """One unseen car's forces at every front and rear ride height: what teams call an aero map.

    The data gives one ride height and a nose angle. The angle is taken to turn the car about the middle of its wheelbase."""
    names = shape_names()
    front, rear = (a.ravel() for a in np.meshgrid(np.linspace(-50, 50, 41), np.linspace(-50, 50, 41)))
    ride, pitch = (front + rear) / 2, np.degrees(np.arctan((front - rear) / WHEELBASE))
    inside = np.abs(pitch) <= 1  # the data has no cars tilted further than this
    front, rear, ride, pitch = front[inside], rear[inside], ride[inside], pitch[inside]
    rows = pd.DataFrame([cars().loc[run, names].astype(float)] * ride.size).assign(Vehicle_Ride_Height=ride, Vehicle_Pitch=pitch)
    return pd.DataFrame({"run": run, "front": front, "rear": rear, **{f: m.predict(rows[names])[0] for f, m in models.items()}})


def made_up(pool, rows) -> pd.DataFrame:
    """Wings nobody has simulated, with what the theory says of each."""
    x = pd.DataFrame(rows, columns=aero.INPUTS)
    return x.join(pd.DataFrame(pool.map(aero.theory, x.to_numpy(float), chunksize=8), columns=THEORY))


def ride_sweep(pool, model, cut) -> pd.DataFrame:
    """Downforce against ride height for a middling wing at three angles."""
    x = made_up(pool, [(h, angle, 0.04, 0.12) for angle in (2.0, 4.0, 6.0) for h in np.linspace(0.085, 0.55, 47)])
    p = ask_wing(model, x)
    return x.assign(cl=p["cl"], cl_sd=p["cl_sd"], cd=p["cd"], steady=x.theory_ideal < cut)


def same_downforce(pool, model, cut, target=1.3) -> pd.DataFrame:
    """Wings that make the same downforce at one ride height, by more angle or by more camber."""
    x = made_up(pool, [(0.25, angle, camber, 0.12) for camber in (0.02, 0.03, 0.04, 0.05, 0.06) for angle in np.linspace(2, 7, 101)])
    x["cl"], x["cd"] = (ask_wing(model, x)[k] for k in ("cl", "cd"))
    best = x.loc[(x.cl - target).abs().groupby(x.camber).idxmin()].reset_index(drop=True)
    for height in (0.20, 0.30):
        best[f"cl_at_{height:.2f}"] = ask_wing(model, made_up(pool, best.assign(h_c=height)[aero.INPUTS].to_numpy()))["cl"]
    return best.assign(steady=best.theory_ideal < cut)


def export(model, cut, car_models, unseen):
    """What the page needs, rounded to what its answers need."""
    num = lambda a, d=9: [float(f"{v:.{d}g}") for v in np.ravel(a)]
    gp = lambda g: {"mean": num(g.x_mean), "sd": num(g.x_sd), "ymean": g.y_mean, "ysd": g.y_sd, "size": float(np.exp(g.theta[-2])),
                    "lengths": num(g.lengths), "weights": num(g.weights, 12)}
    surface = np.load(io.BytesIO(download(WINGS + "surface.npz", "wing-surface.npz")))
    where = {c: i for i, c in enumerate(surface["case_id"])}
    tests = [{"in": num(r[aero.INPUTS], 12), "cl": round(r.cl_down, 4), "cd": round(r.cd, 5),
              "under": num(surface["cp_suction"][where[r.case_id]].round(3)), "over": num(surface["cp_pressure"][where[r.case_id]].round(3))}
             for _, r in unseen.iterrows()]
    t = cars()
    kept = [int(r[4:]) for r in splits()["full_test"]]
    (PAGE / "wing.json").write_text(json.dumps({"cut": cut, "z": num(model.lift.z), "lift": gp(model.lift), "noise": float(np.exp(model.lift.theta[-1])), "drag": gp(model.drag), "drag_z": num(model.drag.z),
                                                "x_c": num(surface["x_c"], 5), "tests": tests}, separators=(",", ":")))
    # How sure the model is needs one big table, so it goes in its own file, which the page fetches after the rest.
    half = np.linalg.inv(np.tril(model.lift.chol[0]))
    (PAGE / "wing-sure.bin").write_bytes(half[np.tril_indices(len(half))].astype("<f8").tobytes())
    first = next(iter(car_models.values()))
    names = shape_names()
    (PAGE / "car.json").write_text(json.dumps({
        "names": names, "z": num(first.z, 7), "forces": {f: gp(m) for f, m in car_models.items()},
        "range": {c: num(t[c].quantile([0.02, 0.98]), 5) for c in SETUP},
        "tests": [{"run": i, "in": num(t.loc[i, names], 6), **{f: round(float(t.loc[i, f]), 4) for f in FORCES}} for i in kept]}, separators=(",", ":")))


def study(pool):
    work_out_theory(pool)
    t = wings()
    ok = t.status == "ok"
    train, test = t.index[ok & (t.split == "train")], t.index[ok & (t.split == "test")]
    jobs = [("unseen", train, test, start, 3) for start in STARTS]
    for name, (column, line, side) in BEYOND.items():
        far = (t[column] < line) if side == "below" else (t[column] > line)
        jobs += [(name, t.index[ok & ~far], t.index[ok & far], start, 3) for start in STARTS]
    for size in SIZES:
        for repeat in range(REPEATS):
            some = np.random.default_rng([size, repeat]).choice(train, size, replace=False)
            jobs += [(f"few {repeat}", some, test, start, 1) for start in STARTS]
    done = list(pool.map(fit_and_score, jobs, chunksize=4))
    scores = pd.DataFrame([row for row, _ in done])
    few = scores[scores.test.str.startswith("few")]
    scores[~scores.test.str.startswith("few")].to_csv(RESULTS / "wing-tests.csv", index=False, float_format="%.4g")
    few.groupby(["fitted_on", "start"]).agg(**{f"{prefix}{name}": (column, lambda v, q=q: v.quantile(q))
                                               for prefix, column in (("", "downforce_error"), ("drag_", "drag_error"))
                                               for name, q in (("low", 0.1), ("typical", 0.5), ("high", 0.9))}).to_csv(RESULTS / "how-many-simulations.csv", float_format="%.4g")
    unseen = done[0][1]
    unseen.to_csv(RESULTS / "unseen-wings.csv", index=False, float_format="%.6g")
    i, j = np.triu_indices(len(unseen), 1)
    rows = []
    for name, guess, truth in (("downforce", unseen.model_cl.to_numpy(), unseen.cl_down.to_numpy()), ("drag", unseen.model_cd.to_numpy(), unseen.cd.to_numpy())):
        gap = np.abs(truth[i] / truth[j] - 1)
        right = np.sign(guess[i] - guess[j]) == np.sign(truth[i] - truth[j])
        rows += [{"of": name, "differ_by_at_least": least, "pairs": int((gap >= least).sum()), "wrong_way_round": int((~right & (gap >= least)).sum())} for least in (0, 0.01, 0.02)]
    pd.DataFrame(rows).to_csv(RESULTS / "which-is-better.csv", index=False)
    alone = t.loc[test]
    pd.DataFrame([{"theory": name, "downforce_error": percent(alone[f"theory_{lift}"], alone.cl_down), "drag_error": percent(alone[drag], alone.cd) if drag else None}
                  for name, lift, drag in (("without friction", "ideal", None), ("with friction", "cl", "theory_cd"))]).to_csv(RESULTS / "theory-alone.csv", index=False, float_format="%.4g")
    picks = pd.DataFrame([row for rows in pool.map(choose_runs, [(start, chosen, seed) for start in ("friction", "nothing") for chosen in (True, False) for seed in range(12)]) for row in rows])
    picks.groupby(["start", "chosen", "simulations"]).downforce_error.quantile([0.1, 0.5, 0.9]).unstack().set_axis(["low", "typical", "high"], axis=1).to_csv(RESULTS / "choosing-simulations.csv", float_format="%.4g")

    learn, check = t[t.split == "train"], t[t.split == "test"]
    cut = aero.breaking_point(learn.theory_ideal, learn.status == "ok")
    steady = []
    for name, part in (("fitted on", learn), ("unseen", check)):
        bad = part.status != "ok"
        steady.append({"wings": name, "settled": int((~bad).sum()), "never_settled": int(bad.sum()), "limit": cut,
                       "caught": int((bad & (part.theory_ideal >= cut)).sum()), "false_alarms": int((~bad & (part.theory_ideal >= cut)).sum()),
                       **{f"auc_{k}": roc_auc_score(bad, v) for k, v in (("ideal_downforce", part.theory_ideal), ("ride_height", -part.h_c), ("angle", part.alpha_deg))}})
    pd.DataFrame(steady).to_csv(RESULTS / "steady-or-not.csv", index=False, float_format="%.4g")

    model = fit_wing(t.loc[train])
    ride_sweep(pool, model, cut).to_csv(RESULTS / "ride-height.csv", index=False, float_format="%.5g")
    same_downforce(pool, model, cut).to_csv(RESULTS / "same-downforce.csv", index=False, float_format="%.5g")

    pd.DataFrame(pool.map(score_car, [(s, f) for s in SPLITS for f in FORCES])).to_csv(RESULTS / "car-tests.csv", index=False, float_format="%.4g")
    car_models = dict(pool.map(fit_car, FORCES))
    setup_effects(car_models).to_csv(RESULTS / "car-setup.csv", index=False, float_format="%.4g")
    aero_map(car_models, 19).to_csv(RESULTS / "aero-map.csv", index=False, float_format="%.4g")
    export(model, cut, car_models, unseen)


def plot_height(curves):
    part = curves[(curves.alpha_deg == 4) & curves.steady]
    fig, ax = plt.subplots(figsize=(9, 5), layout="constrained")
    ax.plot(part.h_c, part.theory_ideal, color=charts.GREY, lw=2.5, ls=(0, (1.5, 1.5)), label="Theory without friction")
    ax.plot(part.h_c, part.theory_cl, color=charts.INK, lw=2.5, ls=(0, (5, 2)), label="Theory with friction")
    ax.plot(part.h_c, part.cl, color=charts.BLUE, lw=3.5, label="With what the model learned")
    top = part.loc[part.cl.idxmax()]
    ax.plot(top.h_c, top.cl, "o", color=charts.BLUE, ms=9)
    ax.annotate(f"Most at {top.h_c:.2f}", (top.h_c, top.cl), (top.h_c, 0.55), ha="center", color=charts.BLUE, fontweight="bold",
                arrowprops={"arrowstyle": "-", "color": charts.BLUE})
    ax.legend(frameon=False, loc="upper right")
    ax.set(xlabel="Height above the ground, as a share of the wing's length front to back", ylabel="Downforce (coefficient)", ylim=(0, 4.5), xlim=(0.08, 0.55))
    ax.grid(axis="y")
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(ASSETS / "aero-setup.png", dpi=170)
    plt.close(fig)


def plot_few(table):
    fig, ax = plt.subplots(figsize=(9, 5), layout="constrained")
    for start, colour, name, style in (("nothing", charts.INK, "Learning from simulations alone", (0, (5, 2))), ("friction", charts.BLUE, "Starting from the theory with friction", "-")):
        part = table[table.start == start]
        ax.fill_between(part.fitted_on, part.low, part.high, color=colour, alpha=0.15, lw=0)
        ax.plot(part.fitted_on, part.typical, color=colour, lw=3, ls=style, marker="o", label=name)
    ax.set_xscale("log")
    ax.set_xticks(SIZES, [str(s) if s not in (15, 30, 60, 120) else "" for s in SIZES])
    ax.minorticks_off()
    ax.set(xlabel="Simulations it learned from", ylabel="Average downforce error on 45 unseen wings (%)", ylim=(0, 10))
    ax.grid(axis="y")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False)
    fig.savefig(ASSETS / "aero-few-simulations.png", dpi=170)
    plt.close(fig)


def plot_setup(table):
    names = {"Vehicle_Pitch": "Tilt the nose up\nby 1.6 degrees", "Vehicle_Ride_Height": "Raise the whole car\nby 80 mm", "Rear_Diffusor_Angle": "Raise the diffuser\nsetting by 80"}
    looks = {"clf": ("Lift at the front wheels", charts.BLUE), "clr": ("Lift at the rear wheels", charts.INK), "cd": ("Drag", charts.GREY)}
    fig, ax = plt.subplots(figsize=(9, 5), layout="constrained")
    for i, change in enumerate(names):
        for j, (force, (_, colour)) in enumerate(looks.items()):
            row = table[(table.change == change) & (table.force == force)].iloc[0]
            y = i + (j - 1) * 0.26
            ax.barh(y, row.average, 0.23, color=colour, label=looks[force][0] if i == 0 else None)
            ax.plot([row.least, row.most], [y, y], color=charts.INK if colour != charts.INK else charts.GREY, lw=2)
    ax.axvline(0, color=charts.INK, lw=1.5)
    ax.set_yticks(range(3), names.values())
    ax.invert_yaxis()
    ax.set_xlabel("Change in the coefficient")
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.legend(frameon=False, loc="lower right")
    fig.savefig(ASSETS / "aero-car-setup.png", dpi=170)
    plt.close(fig)


def plot_choice(table):
    fig, ax = plt.subplots(figsize=(9, 5), layout="constrained")
    for start, chosen, colour, name, style in (("nothing", False, charts.GREY, "No theory, picked at random", (0, (1.5, 1.5))), ("nothing", True, charts.INK, "No theory, picked by the model", (0, (5, 2))),
                                               ("friction", True, charts.BLUE, "Theory, picked by the model", "-")):
        part = table[(table.start == start) & (table.chosen == chosen)]
        ax.plot(part.simulations, part.typical, color=colour, lw=3, ls=style, label=name)
    ax.axhline(1, color=charts.MUTED, lw=1.2)
    ax.set(xlabel="Simulations run", ylabel="Average downforce error on 45 unseen wings (%)", ylim=(0, 8), xlim=(8, 60))
    ax.grid(axis="y")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False)
    fig.savefig(ASSETS / "aero-next-simulation.png", dpi=170)
    plt.close(fig)


def plot_map(table):
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.6), layout="constrained")
    for ax, (force, name, step) in zip(np.ravel(axes), (("clf", "Lift at the front wheels", 0.02), ("clr", "Lift at the rear wheels", 0.01), ("cd", "Drag", 0.01))):
        grid = table.pivot(index="rear", columns="front", values=force)
        levels = np.arange(np.floor(table[force].min() / step), np.ceil(table[force].max() / step) + 1) * step
        ax.contourf(grid.columns, grid.index, grid, levels=levels, cmap=charts.shades("#7f88ff", "#b4b9ee", charts.PALE))
        lines = ax.contour(grid.columns, grid.index, grid, levels=levels, colors=charts.INK, linewidths=1, linestyles="solid")
        ax.clabel(lines, fontsize=9, fmt=lambda v: f"{v:.2f}")
        ax.set_title(name, loc="left", fontsize=12)
        ax.set(xlabel="Front ride height (mm from standard)", ylabel="Rear ride height (mm from standard)", xticks=range(-40, 41, 20), yticks=range(-40, 41, 20))
    fig.savefig(ASSETS / "aero-map.png", dpi=170)
    plt.close(fig)


def draw():
    read = lambda name: pd.read_csv(RESULTS / f"{name}.csv")
    plot_height(read("ride-height"))
    plot_few(read("how-many-simulations"))
    plot_setup(read("car-setup"))
    plot_choice(read("choosing-simulations"))
    plot_map(read("aero-map"))


def main():
    options = argparse.ArgumentParser()
    options.add_argument("--charts", action="store_true")
    if not options.parse_args().charts:
        RESULTS.mkdir(exist_ok=True)
        with ProcessPoolExecutor(4) as pool:
            study(pool)
    draw()


if __name__ == "__main__":
    main()
