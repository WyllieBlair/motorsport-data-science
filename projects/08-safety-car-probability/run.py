"""Estimate safety car chances and write the tables and figure to results/.

Needs the database from projects/01-results-database, and builds it if it is missing.

Usage: python run.py
"""

import sqlite3
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.cautions import (KINDS, after_caution, fit, history, lap_losses, load, log_loss, restart_losses,
                              restart_table, validate)
from racelab.results_db import DATABASE, build

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "safety-car-probability.png"
INK, MUTED, PURPLE, RED = "#1b1446", "#5f5a70", "#4a2c9b", "#ed2024"
FIRST, FIRST_TEST = 2010, 2015  # the long record, and the first season predicted from earlier ones
LIVE = range(2023, 2027)  # seasons with race control messages, needed for virtual safety cars


def margin(difference: pd.Series) -> float:
    return 1.96 * difference.std(ddof=1) / np.sqrt(len(difference))


def plot(table: pd.DataFrame, average: float, path: Path) -> None:
    table = table[table["Races"] >= 5].sort_values(["Chance", "Seen"]).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(8, 7.6), layout="constrained")
    ax.hlines(table.index, table["Low"], table["High"], color=PURPLE, lw=5, alpha=0.3,
              label="80% range")
    ax.scatter(table["Chance"], table.index, color=PURPLE, s=55, zorder=3, label="Model's estimate")
    ax.scatter(table["Seen"], table.index, facecolor="none", edgecolor=RED, linewidth=2, s=70,
               zorder=2, label="Share of races seen")
    ax.axvline(average, color=INK, lw=1, ls=(0, (4, 3)))
    ax.set_yticks(table.index, table["Circuit"], color=INK)
    ax.set_xlim(-0.03, 1.03)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:.0%}")
    ax.set_xlabel("Chance of at least one full safety car in the race", color=MUTED)
    ax.grid(axis="x", color="#e5e2ee", lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1), ncols=3, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def summary(kind: str, races: pd.DataFrame, chosen: pd.DataFrame, every: pd.DataFrame,
            first_test: int | None = None) -> tuple[dict, dict]:
    """The rates of one kind of deployment, and how well they predict seasons left out."""
    model, tested = fit(races, chosen), validate(races, chosen, first_test)
    seasons = {"Seasons": f"{races['Year'].min()} to {races['Year'].max()}"}
    losses = {name: pd.Series(log_loss(tested["Happened"], tested[name]))
              for name in ("Model", "Same everywhere", "This circuit only")}
    rates = {"Kind": kind, **seasons, "Races": len(races), "Deployments": len(chosen),
             "RacesWithOne": races["Race"].isin(chosen["Race"]).mean(), "Lap1": model.first_lap,
             "PerLaterLap": model.rate, "Next10Laps": 1 - np.exp(-10 * model.rate), "Strength": model.strength}
    gain = losses["Same everywhere"] - losses["Model"]
    worse = losses["This circuit only"] - losses["Same everywhere"]
    laps = lap_losses(races, chosen, every)
    better = laps["Every lap alike"] - laps["Lap 1 separate"]
    return rates, {"Kind": kind, **seasons, "RacesPredicted": len(tested),
                   **{name: loss.mean() for name, loss in losses.items()},
                   "ModelGain": gain.mean(), "ModelMargin95": margin(gain),
                   "CircuitOnlyWorseBy": worse.mean(), "CircuitOnlyMargin95": margin(worse),
                   "Lap1Gain": better.mean(), "Lap1Margin95": margin(better)}


def main() -> None:
    db = sqlite3.connect(DATABASE) if DATABASE.exists() else build()
    races, events = history(db, FIRST, max(LIVE))
    live, called = load(LIVE)
    virtual = called[called["Kind"] == KINDS[1]]
    rates, scores = zip(summary(KINDS[0], races, events, events, FIRST_TEST),
                        summary(KINDS[1], live, virtual, called), summary("Either", live, called, called))

    recent = races[races["Year"].isin(LIVE)]
    print(f"Seasons {min(LIVE)} to {max(LIVE)}: {events['Race'].isin(recent['Race']).sum()} full safety cars in the "
          f"long record, {(called['Kind'] == KINDS[0]).sum()} in race control messages, {len(recent)} races")

    laps = restart_table(races, events)
    losses = restart_losses(laps, FIRST_TEST)
    gain = losses["Alike"] - losses["Restart separate"]
    restarts = [{**after_caution(laps), "RacesPredicted": len(losses), "Gain": gain.mean(), "Margin95": margin(gain)}]

    model = fit(races, events)
    had = races["Race"].isin(events["Race"])
    circuits = pd.DataFrame([{
        "Circuit": own["CircuitName"].iloc[0], "Races": len(own), "Seen": had[own.index].mean(),
        "Chance": model.in_race(circuit, int(own["Laps"].median())),
        **dict(zip(("Low", "High"), model.interval(circuit, int(own["Laps"].median())))),
    } for circuit, own in races.groupby("Circuit")])
    years = had.groupby(races["Year"]).mean().rename("RacesWithOne").reset_index()

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    for name, frame in {"rates": rates, "validation": scores, "after-restart": restarts, "circuits": circuits,
                        "seasons": years}.items():
        frame = pd.DataFrame(frame)
        frame.round(4).to_csv(results / f"{name}.csv", index=False)
        print(frame.round(3).to_string(index=False), end="\n\n")
    plot(circuits, had.mean(), SITE_FIGURE)


if __name__ == "__main__":
    main()
