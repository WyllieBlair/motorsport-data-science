"""Estimate safety car chances and write the tables and figure to results/.

Usage: python run.py [--first 2023 --last 2026]
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.cautions import KINDS, after_caution, fit, lap_losses, lap_table, load, log_loss, validate

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "safety-car-probability.png"
INK, MUTED, TEAL, SUNSET = "#001F27", "#5a636d", "#025F73", "#F2A61A"


def margin(difference: pd.Series) -> float:
    return 1.96 * difference.std(ddof=1) / np.sqrt(len(difference))


def plot(table: pd.DataFrame, average: float, path: Path) -> None:
    table = table[table["Races"] >= 3].sort_values(["Chance", "Seen"]).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(8, 7.6), layout="constrained")
    ax.hlines(table.index, table["Low"], table["High"], color=TEAL, lw=5, alpha=0.3,
              label="80% range")
    ax.scatter(table["Chance"], table.index, color=TEAL, s=55, zorder=3, label="Model's estimate")
    ax.scatter(table["Seen"], table.index, facecolor="none", edgecolor=SUNSET, linewidth=2, s=70,
               zorder=2, label="Share of races seen")
    ax.axvline(average, color=INK, lw=1, ls=(0, (4, 3)))
    ax.set_yticks(table.index, table["Circuit"], color=INK)
    ax.set_xlim(-0.03, 1.03)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:.0%}")
    ax.set_xlabel("Chance of at least one full safety car in the race", color=MUTED)
    ax.grid(axis="x", color="#e3e7ea", lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1), ncols=3, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", type=int, default=2023)
    parser.add_argument("--last", type=int, default=2026)
    args = parser.parse_args()
    races, events = load(range(args.first, args.last + 1))
    kinds = {KINDS[0]: events[events["Kind"] == KINDS[0]],
             KINDS[1]: events[events["Kind"] == KINDS[1]], "Either": events}

    rates, scores, clusters = [], [], []
    for kind, chosen in kinds.items():
        model = fit(races, chosen)
        tested = validate(races, chosen)
        laps = lap_losses(races, chosen, events)
        losses = {name: pd.Series(log_loss(tested["Happened"], tested[name]))
                  for name in ("Model", "Same everywhere", "This circuit only")}
        rates.append({"Kind": kind, "Races": len(races), "Deployments": len(chosen),
                      "RacesWithOne": races["Race"].isin(chosen["Race"]).mean(),
                      "Lap1": model.first_lap, "PerLaterLap": model.rate,
                      "Next10Laps": 1 - np.exp(-10 * model.rate), "Strength": model.strength})
        extra = losses["This circuit only"] - losses["Same everywhere"]
        better = laps["Every lap alike"] - laps["Lap 1 separate"]
        more = laps["Lap 1 separate"] - laps["Recent caution separate"]
        scores.append({"Kind": kind, **{name: loss.mean() for name, loss in losses.items()},
                       "CircuitOnlyWorseBy": extra.mean(), "Margin95": margin(extra),
                       "Lap1Gain": better.mean(), "Lap1Margin95": margin(better),
                       "RecentGain": more.mean(), "RecentMargin95": margin(more)})
        clusters.append({"Kind": kind, **after_caution(lap_table(races, chosen, events))})

    chosen = kinds[KINDS[0]]
    model = fit(races, chosen)
    typical = races.groupby("Circuit")["Laps"].median().astype(int)
    had = races["Race"].isin(chosen["Race"])
    circuits = pd.DataFrame([{
        "Circuit": circuit, "Races": int((races["Circuit"] == circuit).sum()),
        "Seen": had[races["Circuit"] == circuit].mean(), "Chance": model.in_race(circuit, laps),
        **dict(zip(("Low", "High"), model.interval(circuit, laps))),
    } for circuit, laps in typical.items()])

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    for name, frame in {"rates": rates, "validation": scores, "after-caution": clusters, "circuits": circuits}.items():
        frame = pd.DataFrame(frame)
        frame.round(4).to_csv(results / f"{name}.csv", index=False)
        print(frame.round(3).to_string(index=False), end="\n\n")
    plot(circuits, had.mean(), SITE_FIGURE)


if __name__ == "__main__":
    main()
