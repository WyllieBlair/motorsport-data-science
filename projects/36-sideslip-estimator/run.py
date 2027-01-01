"""Score the sideslip filter on circuits it has never seen, and draw the charts.

Usage: python run.py            score the test laps, write results/ and the charts
       python run.py --check    score only the laps used while building, and write nothing
       python run.py --charts   redraw the charts without scoring again
"""

import argparse
import json
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

import sessions
from racelab import balance, sideslip
from racelab.charts import BLUE, GREY, GRID, INK, PAPER

HERE = Path(__file__).parent
RESULTS = HERE / "results"
ASSETS = HERE.parents[1] / "docs" / "assets"
TUNING = json.loads((RESULTS / "tuning.json").read_text())
AGO = [0, 6, 15, 30]  # samples back that the learned model can see, up to half a second
FAULTS = {  # sizes chosen beforehand as plausible for a race car's sensors, not measured
    "Yaw rate reads 0.2 degrees a second high": {"YawRate": np.radians(0.2)},
    "Sideways force reads 0.1 m/s2 high": {"Side": 0.1},
    "Steering wheel is 1 degree off centre": {"Wheel": np.radians(1)},
    "Speed reads 1% high": {"Speed": 0.01},
}
SHAKE = {"YawRate": np.radians(0.1), "Side": 0.3}  # random noise on every sample
EXTENDED, FIXED, LINEAR = "Extended filter", "Extended filter, fixed grip", "Linear filter"
LEARNED, ADDING, ZERO = "Machine learning", "Adding up the sensors", "Assume no slip"


def clues(lap: pd.DataFrame) -> np.ndarray:
    """What the learned model sees: the same sensors as the filter, now and a little earlier."""
    table = lap[sideslip.INPUTS + sideslip.SENSORS]
    return np.hstack([table.shift(n).bfill().to_numpy() for n in AGO])


def methods(learn: dict) -> dict:
    """Every way of estimating sideslip, each taking laps and returning radians."""
    dry = [lap for name, laps in learn.items() if not sessions.LEARN[name][2] for lap in laps]
    every = [lap for laps in learn.values() for lap in laps]
    car, plain = sideslip.fit(dry), sideslip.fit(dry, sideslip.linear)
    extended, linear = (sideslip.Tuning(**TUNING[name]) for name in (EXTENDED, LINEAR))
    use = [lap["Speed"].to_numpy() > sideslip.SLOWEST for lap in every]
    model = HistGradientBoostingRegressor(random_state=1).fit(
        np.vstack([clues(lap)[u] for lap, u in zip(every, use)]),
        np.concatenate([lap["True"].to_numpy()[u] for lap, u in zip(every, use)]))

    def angles(car, tuning):
        return lambda laps: [r["Sideslip"].to_numpy() for r in sideslip.run(laps, car, tuning)]

    return {"car": car, "tuning": extended, "ways": {
        ZERO: lambda laps: [np.zeros(len(lap)) for lap in laps],
        ADDING: lambda laps: [sideslip.adding_up(lap, TUNING["Adding up"]) for lap in laps],
        LEARNED: lambda laps: [model.predict(clues(lap)) for lap in laps],
        LINEAR: angles(plain, linear),
        FIXED: angles(car, replace(extended, grip=1e-6)),
        EXTENDED: angles(car, extended)}}


def compare(groups: dict, ways: dict) -> pd.DataFrame:
    rows = []
    for way, estimate in ways.items():
        every = iter(estimate([lap for laps in groups.values() for lap in laps]))
        for name, laps in groups.items():
            rows.append({"Session": name, "Way": way, **sideslip.score(laps, [next(every) for _ in laps])})
    return pd.DataFrame(rows)


def bends(lap: pd.DataFrame) -> list[slice]:
    """Each stretch of at least a second in one corner, in samples."""
    inside = sideslip.counted(lap)
    edges = np.flatnonzero(np.diff(np.r_[False, inside, False]))
    return [slice(a, b) for a, b in zip(edges[::2], edges[1::2]) if lap["Time"].iloc[b - 1] - lap["Time"].iloc[a] >= 1]


def details(groups: dict, car, tuning) -> tuple[pd.DataFrame, dict]:
    """For each session: how honest the range is, the error in each corner's largest angle, and the grip it found."""
    rows, runs = [], {}
    results = iter(sideslip.run([lap for laps in groups.values() for lap in laps], car, tuning))
    for name, laps in groups.items():
        runs[name] = [next(results) for _ in laps]
        inside, peaks, grip = [], [], []
        for lap, result in zip(laps, runs[name]):
            use = sideslip.counted(lap)
            inside.append((np.abs(result["Sideslip"] - lap["True"]) <= sideslip.SIGMA95 * result["Spread"])[use])
            grip.append(result["Grip"][use])
            peaks += [np.degrees(result["Sideslip"].iloc[b].abs().max() - lap["True"].iloc[b].abs().max()) for b in bends(lap)]
        rows.append({"Session": name, "InRange": 100 * np.concatenate(inside).mean(), "Corners": len(peaks),
                     "PeakError": np.median(np.abs(peaks)), "PeakWithinDegree": 100 * np.mean(np.abs(peaks) <= 1),
                     "Grip": np.median(np.concatenate(grip))})
    return pd.DataFrame(rows), runs


def spoil(lap: pd.DataFrame, fault: dict, way: int, rng=None) -> pd.DataFrame:
    out = lap.copy()
    for column, size in fault.items():
        out[column] = lap[column] * (1 + way * size) if column == "Speed" else lap[column] + way * size
    if rng is not None:
        for column, size in SHAKE.items():
            out[column] = out[column] + rng.normal(0, size, len(lap))
    return out


def faulty(laps: list, car, tuning) -> pd.DataFrame:
    """Error with sensors that are a little wrong, each way round."""
    everything = {column: size for fault in FAULTS.values() for column, size in fault.items()}
    cases = {"Perfect sensors": {}, **FAULTS, "All four, and noise": everything}
    rows = []
    for name, fault in cases.items():
        row = {"Sensors": name}
        for way, column in ((1, "High"), (-1, "Low")):
            rng = np.random.default_rng(1) if name.startswith("All") else None
            spoiled = [spoil(lap, fault, way, rng) for lap in laps]
            guesses = [r["Sideslip"].to_numpy() for r in sideslip.run(spoiled, car, tuning)]
            row[column] = sideslip.score(laps, guesses)["RMS"]
        rows.append(row)
    return pd.DataFrame(rows)


def figure(height: float, rows: int = 1, **extra):
    fig, axes = plt.subplots(rows, 1, figsize=(9.5, height), layout="constrained", facecolor=PAPER, **extra)
    for ax in np.atleast_1d(axes):
        ax.set_facecolor(PAPER)
        ax.grid(color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, colors=INK)
    return fig, axes


def save(fig, name: str) -> None:
    fig.savefig(ASSETS / name, dpi=200, facecolor=PAPER)
    plt.close(fig)


def draw_lap(trace: pd.DataFrame) -> None:
    fig, ax = figure(4.6)
    time = trace["Time"]
    ax.fill_between(time, trace["Low"], trace["High"], color=BLUE, alpha=0.2, lw=0, label="Its own 95% range")
    ax.plot(time, trace["True"], color=INK, lw=2, label="True angle")
    ax.plot(time, trace["Estimate"], color=BLUE, lw=2, label="Filter's estimate")
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_xlim(time.min(), time.max())
    ax.set_xlabel("Seconds into the lap", color=INK)
    ax.set_ylabel("Sideslip, degrees", color=INK)
    fig.legend(loc="outside upper left", ncols=3, frameon=False, labelcolor=INK)
    save(fig, "sideslip-lap.png")


def draw_methods(table: pd.DataFrame) -> None:
    order = [ZERO, ADDING, LEARNED, LINEAR, FIXED, EXTENDED]
    fig, ax = figure(4.6)
    ax.grid(axis="y", visible=False)
    for y, way in enumerate(order):
        for group, colour, shift in (("Dry", BLUE, -0.14), ("Rain", INK, 0.14)):
            values = table[(table["Way"] == way) & (table["Session"].str.contains("rain") == (group == "Rain"))]["RMS"]
            ax.plot([0, values.mean()], [y + shift] * 2, color=colour, lw=7, solid_capstyle="butt",
                    label=f"{group}, average" if not y else None)
            ax.scatter(values, [y + shift] * len(values), s=22, color=PAPER, edgecolor=colour, zorder=3,
                       label="Each session" if not y and group == "Rain" else None)
    ax.set_yticks(range(len(order)), order)
    ax.invert_yaxis()
    ax.set_xlim(0)
    ax.set_xlabel("Typical error in corners (root mean square), degrees", color=INK)
    fig.legend(loc="outside upper left", ncols=3, frameon=False, labelcolor=INK)
    save(fig, "sideslip-methods.png")


def draw_grip(table: pd.DataFrame) -> None:
    fig, ax = figure(4.2)
    for name, colour in (("Dry", BLUE), ("Rain", INK)):
        rows = table[table["Group"] == name]
        ax.fill_between(rows["Share"], rows["Low"], rows["High"], color=colour, alpha=0.15, lw=0)
        ax.plot(rows["Share"], rows["Middle"], color=colour, lw=2.2, label=name)
    ax.axhline(100, color=GREY, lw=1)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of the lap, %", color=INK)
    ax.set_ylabel("Grip the filter thinks it has,\n% of a dry track", color=INK)
    fig.legend(loc="outside upper left", ncols=2, frameon=False, labelcolor=INK)
    save(fig, "sideslip-grip.png")


def charts() -> None:
    draw_lap(pd.read_csv(RESULTS / "lap-shown.csv"))
    draw_methods(pd.read_csv(RESULTS / "errors.csv"))
    draw_grip(pd.read_csv(RESULTS / "grip.csv"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--charts", action="store_true")
    args = parser.parse_args()
    if args.charts:
        return charts()
    made = methods(sessions.load(sessions.LEARN))
    groups = sessions.load(sessions.CHECK if args.check else sessions.TEST)
    errors = compare(groups, made["ways"])
    more, runs = details(groups, made["car"], made["tuning"])
    print(errors.pivot(index="Way", columns="Session", values="RMS").round(2).to_string())
    print(more.round(2).to_string(index=False))
    if args.check:
        return
    dry = {name: laps for name, laps in groups.items() if not sessions.TEST[name][2]}
    errors.round(3).to_csv(RESULTS / "errors.csv", index=False)
    more.round(2).to_csv(RESULTS / "sessions.csv", index=False)
    wrong = faulty([laps[0] for laps in dry.values()], made["car"], made["tuning"])
    wrong.round(3).to_csv(RESULTS / "faulty-sensors.csv", index=False)
    print(wrong.round(2).to_string(index=False))
    errors["Rain"] = errors["Session"].str.contains("rain")
    print(errors.groupby(["Way", "Rain"])[["RMS", "P95"]].mean().unstack().round(2).to_string())
    pd.Series(made["car"].__dict__).round(4).to_csv(RESULTS / "car.csv", header=["Value"], index_label="Part")

    # The lap shown is the dry one with the middle error, so that it is neither the best nor the worst.
    each = sorted((sideslip.score([lap], [run["Sideslip"].to_numpy()])["RMS"], name, i) for name, laps in dry.items()
                  for i, (lap, run) in enumerate(zip(laps, runs[name])))
    size, name, i = each[len(each) // 2]
    print(f"Lap shown: {name}, {size:.2f} degrees. All dry laps {each[0][0]:.2f} to {each[-1][0]:.2f}")
    lap, run = dry[name][i], runs[name][i]
    reach = sideslip.SIGMA95 * run["Spread"]
    pd.DataFrame({"Time": lap["Time"], "True": np.degrees(lap["True"]), "Estimate": np.degrees(run["Sideslip"]),
                  "Low": np.degrees(run["Sideslip"] - reach), "High": np.degrees(run["Sideslip"] + reach)}
                 ).iloc[::4].round(3).to_csv(RESULTS / "lap-shown.csv", index=False)
    places, rows = np.linspace(0.005, 0.995, 100), []
    for group, rain in (("Dry", False), ("Rain", True)):
        grip = np.array([np.interp(places, lap["Share"], 100 * run["Grip"]) for name, laps in groups.items()
                         if sessions.TEST[name][2] == rain for lap, run in zip(laps, runs[name])])
        rows.append(pd.DataFrame({"Group": group, "Share": 100 * places, "Low": np.percentile(grip, 10, axis=0),
                                  "Middle": np.median(grip, axis=0), "High": np.percentile(grip, 90, axis=0)}))
    pd.concat(rows).round(1).to_csv(RESULTS / "grip.csv", index=False)
    charts()


if __name__ == "__main__":
    main()
