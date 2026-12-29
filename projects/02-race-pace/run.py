"""Measure race pace in every dry race of a season, and compare it with the winner.

Writes tables to results/ and the figures to docs/assets/.

Usage: python run.py [--year 2024]
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab import openf1
from racelab.pace import MEASURES, MIN_SEPARATION, half_race_change, measures, resample, separation
from racelab.tyres import DRY, clean_laps

MAX_WET = 0.05  # share of laps on wet-weather tyres
RUNS = 1000
MIN_RACES = 15  # races needed to appear in the season ranking

HERE = Path(__file__).parent
ASSETS = HERE.parents[1] / "docs" / "assets"
NAVY, TEAL, WHITE, ACCENT, GRID = "#001F27", "#025F73", "#F8F8FF", "#F2A61A", "#DCE4EA"


def race_report(year: int, circuit: str) -> tuple[dict, pd.DataFrame | None]:
    """One summary row, and the pace table if the race could be measured."""
    raw = openf1.race_laps(year, circuit)
    row = {"Race": circuit}
    if raw["Compound"].isin(["INTERMEDIATE", "WET"]).mean() > MAX_WET:
        return row | {"Excluded": "wet"}, None
    clean = clean_laps(raw)
    row["Separation"] = separation(clean)
    if row["Separation"] < MIN_SEPARATION:
        return row | {"Excluded": "fuel and tyre wear not separable"}, None

    table = measures(raw, clean)
    levels = resample(clean, table.index, RUNS)
    for driver in table.index:
        table.loc[driver, "ShareQuickest"] = (levels.idxmin(axis=1) == driver).mean()

    result = openf1.race_result(year, circuit).set_index("Driver")["Position"]
    table["Finish"] = result.reindex(table.index)
    winner = result.idxmin()
    rival = table["Adjusted"].drop(winner).idxmin()
    low, high = np.percentile(levels[winner] - levels[rival], [2.5, 97.5])
    change = half_race_change(clean)
    row |= {
        "Winner": winner, **{m: table[m].idxmin() for m in MEASURES},
        "Rival": rival, "WinnerGap": table.loc[winner, "Adjusted"] - table.loc[rival, "Adjusted"],
        "Low": low, "High": high, "LapSeconds": clean["LapTime"].median(),
        "RawLaps": len(raw), "CleanLaps": len(clean),
        "HalfChangeClean": change["Clean"], "HalfChangeAdjusted": change["Adjusted"],
    }
    table.insert(0, "Race", circuit)
    return row, table.sort_values("Adjusted").reset_index()


def style(ax) -> None:
    ax.set_facecolor(WHITE)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=NAVY)


def plot_winners(races: pd.DataFrame, path: Path) -> None:
    rows = races.iloc[::-1].reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(8, 8.6), layout="constrained", facecolor=WHITE)
    style(ax)
    ax.axvline(0, color=NAVY, lw=1)
    for ahead, colour, marker, label in [(True, TEAL, "o", "Winner had the quickest pace"),
                                         (False, ACCENT, "D", "Another driver was quicker")]:
        part = rows[(rows["WinnerGap"] < 0) == ahead]
        ax.hlines(part.index, part["Low"], part["High"], color=colour, lw=2.5)
        ax.scatter(part["WinnerGap"], part.index, s=60, color=colour, marker=marker,
                   edgecolor=NAVY, linewidth=0.8, zorder=3, label=label)
    ax.set_yticks(rows.index, rows["Race"] + "  " + rows["Winner"])
    right = rows["High"].max() + 0.08
    for i, rival in rows["Rival"].items():
        ax.text(right, i, f"vs {rival}", va="center", fontsize=9, color=NAVY)
    ax.set_ylim(-0.7, len(rows) - 0.3)
    ax.set_xlabel("Winner's adjusted pace against the quickest other driver, seconds per lap\n"
                  "Left of zero: the winner was quicker. Bars show 95% intervals.", color=NAVY)
    fig.legend(loc="outside upper left", ncols=2, frameon=False, labelcolor=NAVY)
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def plot_season(season: pd.DataFrame, path: Path) -> None:
    rows = season.iloc[::-1].reset_index()
    fig, ax = plt.subplots(figsize=(8, 1 + 0.32 * len(rows)), layout="constrained", facecolor=WHITE)
    style(ax)
    ax.barh(rows.index, rows["GapPercent"], height=0.62, color=TEAL)
    for i, value in rows["GapPercent"].items():
        ax.text(value + 0.015, i, f"{value:.2f}", va="center", fontsize=9, color=NAVY)
    ax.set_yticks(rows.index, rows["Driver"])
    ax.set_ylim(-0.6, len(rows) - 0.4)
    ax.set_xlabel("Average gap to the quickest driver of each race, % of lap time", color=NAVY)
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--year", type=int, default=2024)
    year = parser.parse_args().year

    circuits = openf1.get("sessions", year=year, session_name="Race")["circuit_short_name"]
    reports = [race_report(year, c) for c in circuits]
    races = pd.DataFrame([row for row, _ in reports])
    pace = pd.concat([table for _, table in reports if table is not None], ignore_index=True)
    used = races[races["Excluded"].isna()].drop(columns="Excluded")

    pace["GapPercent"] = 100 * pace["Adjusted"] / pace["Race"].map(used.set_index("Race")["LapSeconds"])
    season = pace.groupby("Driver")["GapPercent"].agg(GapPercent="mean", Races="size")
    season = season[season["Races"] >= MIN_RACES].sort_values("GapPercent")

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    races.round(4).to_csv(results / "races.csv", index=False)
    pace.round(4).to_csv(results / "pace.csv", index=False)
    season.round(4).to_csv(results / "season.csv")
    ASSETS.mkdir(parents=True, exist_ok=True)
    plot_winners(used, ASSETS / "race-pace.png")
    plot_season(season, ASSETS / "race-pace-season.png")

    print(used.round(3).to_string(index=False), season.round(3).to_string(), sep="\n\n")
    print(races.loc[races["Excluded"].notna(), ["Race", "Separation", "Excluded"]].to_string(index=False))
    print(f"\nRaces: {len(used)}")
    for m in MEASURES:
        print(f"Winner quickest on {m}: {(used[m] == used['Winner']).sum()}")
    print(f"Winner clearly quickest: {(used['High'] < 0).sum()}, clearly beaten: {(used['Low'] > 0).sum()}")
    print(used[["RawLaps", "CleanLaps"]].sum().to_string())
    print(used[["HalfChangeClean", "HalfChangeAdjusted"]].mean().round(3).to_string())
    print("Races steadier when adjusted:", (used["HalfChangeAdjusted"] < used["HalfChangeClean"]).sum())


if __name__ == "__main__":
    main()
