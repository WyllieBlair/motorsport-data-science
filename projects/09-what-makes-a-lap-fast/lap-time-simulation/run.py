"""Fit a point-mass car to real pole laps, then change one property at a time.

Writes tables to results/ and the figures to docs/assets/.

Usage: python run.py [--year 2024] [--example Monza]
"""

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from itertools import product
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # each circuit already has its own process

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.charts import BLUE, DARK, GREY, GRID, INK, PALE, PAPER, WHITE, shades, surname
from racelab import openf1, tracks
from racelab import telemetry as tm
from racelab.carfit import FITTED, MAX_MISMATCH, Circuit, fit, load
from racelab.laptime import Car, lap_time, stack

CHANGES = {"grip": 1.01, "power": 1.01, "mass": 0.99, "downforce": 1.01, "drag": 0.99}
LABELS = {"grip": "1% more grip", "power": "1% more power", "mass": "1% less mass",
          "downforce": "1% more downforce", "drag": "1% less drag"}

HERE = Path(__file__).parent
TYRES = HERE / "tyres.csv"  # the compounds taken to each race, from the race pages on Wikipedia
SEASONS = [2023, 2024, 2025]
MARKS = dict(zip(SEASONS, "^os"))
ASSETS = HERE.parents[2] / "docs" / "assets"


def load_dry(name: str, year: int) -> Circuit | None:
    """The pole lap of the first dry qualifying session, this season or the next."""
    return load(name, year) or load(name, year + 1)


def check(circuits: list[Circuit], i: int) -> dict:
    """Predict one circuit with a car fitted to all the others."""
    c = circuits[i]
    speed = c.simulate(fit(circuits[:i] + circuits[i + 1:]))
    error = c.compare(speed) - c.speed
    predicted = float(lap_time(speed, c.step))
    return {"Circuit": c.name, "Year": c.year, "Pole": c.pole, "Predicted": predicted,
            "ErrorPercent": 100 * (predicted / c.pole - 1),
            "SpeedError": 3.6 * np.sqrt((error**2).mean()),
            "Correlation": np.corrcoef(c.compare(speed), c.speed)[0, 1],
            "TopSpeed": 3.6 * c.speed.max(), "PredictedTopSpeed": 3.6 * speed.max(),
            "Mismatch": c.mismatch, "AirDensity": c.density}


def sensitivity(c: Circuit, car: Car) -> dict:
    """Seconds gained by a 1% improvement in each property, and the worth of a wing."""
    cars = stack([car] + [car.scaled(**{n: f}) for n, f in CHANGES.items()]
                 + [car.scaled(downforce=1.1), car.scaled(drag=1.1)])
    times = c.time(cars)
    row = {"Circuit": c.name, "LapTime": times[0]}
    row |= {n: times[0] - t for n, t in zip(CHANGES, times[1:])}
    # The extra drag, in percent, that would cancel the gain from 10% more downforce.
    row["DragWorth"] = 10 * (times[0] - times[-2]) / (times[-1] - times[0])
    return row


def grip_shown(weekend: tuple[str, int], car: Car) -> dict | None:
    """The grip that makes the shared car match one real pole lap, against its usual grip."""
    name, year = weekend
    c = load(name, year)
    if c is None or c.mismatch >= MAX_MISMATCH or not c.compound:
        return None
    tyres = pd.read_csv(TYRES).set_index(["Year", "Circuit"]).loc[(year, name)]
    return {"Circuit": name, "Year": year, "Pole": c.pole, "Grip": fit([c], car, ["grip"]).grip / car.grip,
            "Compound": int(tyres[c.compound.title()]), "ErrorPercent": 100 * (float(c.time(car)) / c.pole - 1)}


def plot_grip(table: pd.DataFrame, path: Path) -> None:
    """One row per circuit, one mark per season, coloured by the tyre used."""
    order = table.groupby("Circuit")["Grip"].mean().sort_values().index[::-1]
    fig, ax = plt.subplots(figsize=(8, 1.8 + 0.4 * len(order)), layout="constrained", facecolor=PAPER)
    style(ax)
    ax.axvline(0, color=INK, lw=1)
    percent = 100 * (table["Grip"] - 1)
    y = table["Circuit"].map({name: i for i, name in enumerate(order)})
    for i, name in enumerate(order):
        own = percent[table["Circuit"] == name]
        ax.plot([own.min(), own.max()], [i, i], color=GRID, lw=5, zorder=1, solid_capstyle="round")
    colours = {3: BLUE, 4: GREY, 5: DARK, 6: INK}
    kinds = {3: "hardest range", 4: "middle range", 5: "softest range", 6: "softest of all"}
    for (compound, year), rows in table.groupby(["Compound", "Year"]):
        ax.scatter(percent[rows.index], y[rows.index], s=75, marker=MARKS[year], color=colours[compound], edgecolor=INK,
                   linewidth=0.8, zorder=3)
    handles = [plt.Line2D([], [], marker="s", ls="", ms=9, color=colours[c], label=f"C{c} tyre, {kinds[c]}")
               for c in sorted(table["Compound"].unique())]
    handles += [plt.Line2D([], [], marker=MARKS[y], ls="", ms=8, color="none", markeredgecolor=INK, label=str(y))
                for y in sorted(table["Year"].unique())]
    ax.set_yticks(range(len(order)), order)
    ax.set_xlabel("Grip shown by the pole lap against the shared car, percent", color=INK)
    fig.legend(handles=handles, loc="outside upper left", ncols=3, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def style(ax, axis: str = "x") -> None:
    ax.set_facecolor(PAPER)
    ax.grid(axis=axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)


def plot_wing(table: pd.DataFrame, path: Path) -> None:
    rows = table.sort_values("DragWorth").reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(8, 1.4 + 0.36 * len(rows)), layout="constrained", facecolor=PAPER)
    style(ax)
    ax.barh(rows.index, rows["DragWorth"], height=0.64, color=DARK)
    for i, value in rows["DragWorth"].items():
        ax.text(value + 0.3, i, f"{value:.0f}%", va="center", color=INK)
    ax.set_yticks(rows.index, rows["Circuit"])
    ax.set_ylim(-0.6, len(rows) - 0.4)
    ax.set_xlabel("Extra drag worth accepting for 10% more downforce", color=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def plot_sensitivity(table: pd.DataFrame, path: Path) -> None:
    rows = table.sort_values("DragWorth").reset_index(drop=True)
    names = list(CHANGES)
    values = rows[names].to_numpy()
    fig, ax = plt.subplots(figsize=(8, 1.4 + 0.36 * len(rows)), layout="constrained", facecolor=PAPER)
    scale = shades(PALE, DARK)
    ax.imshow(values, aspect="auto", cmap=scale, vmin=0, origin="lower")
    for (i, j), value in np.ndenumerate(values):
        ax.text(j, i, f"{value:.2f}", ha="center", va="center",
                color=WHITE if value > 0.55 * values.max() else INK)
    ax.set_yticks(rows.index, rows["Circuit"])
    ax.set_xticks(range(len(names)), [LABELS[n].replace(" more ", " more\n").replace(" less ", " less\n")
                                      for n in names])
    ax.xaxis.tick_top()
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    ax.set_xlabel("Seconds gained per lap", color=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def trace(c: Circuit, speed: np.ndarray) -> pd.DataFrame:
    """Real and simulated speed round one lap, about every 10 metres."""
    table = pd.DataFrame({"Km": np.linspace(0, c.step.sum() / 1000, len(c.speed)), "Real": c.speed * 3.6,
                          "Simulated": c.compare(speed) * 3.6})
    table = table.iloc[::max(len(table) // 550, 1)]
    return table.assign(Circuit=c.name, Driver=c.driver, Pole=c.pole, Predicted=float(lap_time(speed, c.step)))


def plot_trace(table: pd.DataFrame, path: Path) -> None:
    about = table.iloc[0]
    fig, ax = plt.subplots(figsize=(10, 4.2), layout="constrained", facecolor=PAPER)
    style(ax, "y")
    ax.plot(table["Km"], table["Real"], color=DARK, lw=2, label=f"{surname(about['Driver'])}'s real lap, {about['Pole']:.1f} s")
    ax.plot(table["Km"], table["Simulated"], color=BLUE, lw=1.8, label=f"The simulated lap, {about['Predicted']:.1f} s")
    ax.set_xlim(0, table["Km"].max())
    ax.set_ylabel("Speed, km/h", color=INK)
    ax.set_xlabel(f"Distance round {about['Circuit']}, km. Each dip is a corner.", color=INK)
    fig.legend(loc="outside upper left", ncols=2, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument("--example", help="circuit to draw, instead of a typical one")
    args = parser.parse_args()

    held = set(openf1.get("sessions", year=args.year, session_name="Qualifying")["circuit_short_name"])
    names = [n for n in tracks.NAMES if n in held]
    for name in names:  # download one at a time, then use every core
        for season in (args.year, args.year + 1):
            laps, _ = tm.fetch_session(season, name)
            if tm.usable(laps):
                break
        tracks.read("racelines", name)
    with ProcessPoolExecutor() as pool:
        loaded = list(pool.map(partial(load_dry, year=args.year), names))
        circuits = [c for c in loaded if c and c.mismatch < MAX_MISMATCH]
        checks = pd.DataFrame(pool.map(partial(check, circuits), range(len(circuits))))
        car = fit(circuits)
        # Each team picks a wing for each circuit: let that alone vary, to compare with the advice.
        # The same circuits in other seasons show whether an error belongs to the circuit.
        ran = set(pd.read_csv(TYRES).set_index(["Circuit", "Year"]).index)
        weekends = [w for w in product([c.name for c in circuits], SEASONS) if w in ran]
        for name, year in weekends:
            tm.fetch_session(year, name)
        grip = pd.DataFrame([g for g in pool.map(partial(grip_shown, car=car), weekends) if g])
        own = list(pool.map(partial(fit, start=car, names=["downforce", "drag"]), [[c] for c in circuits]))
    table = pd.DataFrame([sensitivity(c, car) for c in circuits])
    table["OwnDownforce"] = [c.downforce / car.downforce for c in own]
    table["OwnDrag"] = [c.drag / car.drag for c in own]

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    checks.round(4).to_csv(results / "validation.csv", index=False)
    table.round(4).to_csv(results / "sensitivity.csv", index=False)
    grip.round(4).to_csv(results / "grip.csv", index=False)
    pd.Series({n: getattr(car, n) for n in [*FITTED, "mass"]}).round(4).to_csv(
        results / "car.csv", header=["Value"], index_label="Property")
    ASSETS.mkdir(parents=True, exist_ok=True)
    plot_wing(table, ASSETS / "lap-time-simulation.png")
    plot_sensitivity(table, ASSETS / "lap-time-sensitivity.png")
    plot_grip(grip, ASSETS / "lap-time-grip.png")
    # Draw a typical circuit, neither the best nor the worst predicted.
    typical = checks["ErrorPercent"].abs().rank(method="first").sub((len(checks) + 1) // 2).abs().idxmin()
    i = next((i for i, c in enumerate(circuits) if c.name == args.example), typical)
    drawn = trace(circuits[i], circuits[i].simulate(fit(circuits[:i] + circuits[i + 1:])))
    drawn.round(3).to_csv(results / "trace.csv", index=False)
    plot_trace(drawn, ASSETS / "lap-time-trace.png")

    print(car)
    print(checks.round(2).to_string(index=False))
    print(table.round(3).to_string(index=False))
    print(grip.pivot(index="Circuit", columns="Year", values="Grip").round(3).to_string())
    print(grip.pivot(index="Circuit", columns="Year", values="Compound").to_string())
    print(grip.groupby("Compound")["Grip"].agg(["mean", "count"]).round(3).to_string())
    print("Left out:", [(n, "wet" if c is None else f"{c.mismatch:.1f} m") for n, c in zip(names, loaded)
                        if c is None or c.mismatch >= MAX_MISMATCH])
    error = checks["ErrorPercent"]
    print(f"Lap time error: typical {error.abs().mean():.2f}%, bias {error.mean():.2f}%, worst {error.abs().max():.2f}%")
    print("Speed error, km/h:", checks["SpeedError"].mean().round(1))
    print("Rank agreement of drag worth with fitted drag, and with real top speed:",
          table["DragWorth"].corr(table["OwnDrag"], method="spearman").round(2),
          table["DragWorth"].corr(checks["TopSpeed"], method="spearman").round(2))


if __name__ == "__main__":
    main()
