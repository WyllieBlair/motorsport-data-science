"""Draws the project's charts from the saved results.

    python charts.py
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from racelab.charts import BLUE, DARK, GREY, GRID, INK, PALE, PAPER, WHITE

HERE = Path(__file__).parent
ASSETS = HERE.parents[1] / "docs" / "assets"


def read(name, **kwargs):
    return pd.read_csv(HERE / "results" / f"{name}.csv", **kwargs)


def style(ax, axis="y"):
    ax.grid(axis=axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)


def save(fig, name):
    fig.savefig(ASSETS / name, dpi=200, facecolor=PAPER)
    plt.close(fig)


def middle_race(trace):
    """The race whose own score is the middle one, among those with a safety car, so the picture is not a lucky pick."""
    scores = {key: roc_auc_score(rows["SafetyCar"], rows["Unit"]) for key, rows in trace.groupby(["Year", "Race"]) if rows["SafetyCar"].sum() >= 3}
    order = sorted(scores, key=scores.get)
    return order[len(order) // 2]


def plot_unit(trace):
    year, race = middle_race(trace)
    rows = trace[(trace["Year"] == year) & (trace["Race"] == race)]
    laps = rows["Lap"].to_numpy() + 1
    fig, ax = plt.subplots(figsize=(9, 3.8), layout="constrained")
    style(ax)
    out, first = rows["SafetyCar"].to_numpy() == 1, True
    for lap in laps[out]:
        ax.axvspan(lap - 0.5, lap + 0.5, color=PALE, lw=0, label="Safety car out" if first else None)
        first = False
    ax.plot(laps, rows["Unit"], color=BLUE, lw=2.4, label="One number inside the model")
    ax.set_xlabel(f"Lap of the {year} {race}")
    ax.set_yticks([])
    ax.set_xlim(0.5, laps.max() + 0.5)
    fig.legend(loc="outside upper left", ncols=2, frameon=False)
    save(fig, "race-transformer-safety-car.png")


def plot_scores(stages):
    """Average places out for cars that finished, from each point of the race."""
    fig, ax = plt.subplots(figsize=(8, 3.8), layout="constrained")
    style(ax)
    x = np.arange(len(stages))
    for k, (name, colour) in enumerate([("The model", BLUE), ("Running order stays as it is", DARK)]):
        bars = ax.bar(x + (k - 0.5) * 0.4, stages[name], 0.38, color=colour, label=name)
        for bar, value in zip(bars, stages[name]):
            ax.text(bar.get_x() + bar.get_width() / 2, value - 0.08, f"{value:.1f}", ha="center", va="top", color=WHITE, fontweight="bold")
    ax.set_xticks(x, [name.replace(" ", "\n", 1) if fig.get_figwidth() < 6 else name for name in stages.index])
    ax.set_ylabel("Places out, on average")
    fig.legend(loc="outside upper left", ncols=2, frameon=False)
    save(fig, "race-transformer-scores.png")


def plot_trust(rows):
    """When it says something is 30% likely, does it happen 30% of the time?"""
    fig, ax = plt.subplots(figsize=(8, 4.4), layout="constrained")
    style(ax, "both")
    ax.plot([0, 100], [0, 100], color=INK, lw=1, ls=(0, (4, 3)), label="Exactly right")
    for name, limit, colour, mark in (("Podium", 3, BLUE, "o"), ("Points", 10, DARK, "s")):
        band = pd.cut(rows[name], np.linspace(0, 1, 11), include_lowest=True)
        table = pd.DataFrame({"said": rows[name], "real": rows["Actual"] <= limit}).groupby(band, observed=True).agg(
            said=("said", "mean"), real=("real", "mean"), n=("real", "size"))
        table = table[table["n"] >= 20]
        ax.plot(100 * table["said"], 100 * table["real"], color=colour, lw=2, marker=mark, ms=7, label=f"{name} finish")
    ax.set(xlabel="The chance the model gave", ylabel="How often it happened", xlim=(-2, 102), ylim=(-2, 102))
    ticks = [0, 25, 50, 75, 100]
    ax.set_xticks(ticks, [f"{t}%" for t in ticks])
    ax.set_yticks(ticks, [f"{t}%" for t in ticks])
    fig.legend(loc="outside upper left", ncols=3, frameon=False)
    save(fig, "race-transformer-trust.png")


def stages(rows):
    ended = rows[~rows["Out"]]
    names = {0.0: "From the grid", 0.25: "A quarter in", 0.5: "Half way", 0.75: "Three quarters in"}
    return pd.DataFrame({"The model": (ended["Middle"] - ended["Actual"]).abs().groupby(ended["Share"]).mean(),
                         "Running order stays as it is": (ended["Now"] - ended["Actual"]).abs().groupby(ended["Share"]).mean()}).rename(index=names)


def main():
    rows = read("test")
    plot_scores(stages(rows))
    plot_trust(rows)
    plot_unit(read("safety-car"))


if __name__ == "__main__":
    main()
