"""Measure race pace in every dry race of each season, and compare it with the winner.

Writes tables to results/ and the figures to docs/assets/.

Usage: python run.py [--years 2023 2024 2025 2026]
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.error import HTTPError

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.charts import BLUE, DARK, GRID, INK, PAPER, surname
from racelab import openf1
from racelab.pace import MEASURES, MIN_SEPARATION, half_race_change, measures, resample, separation
from racelab.tyres import DRY, clean_laps

MAX_WET = 0.05  # share of laps on wet-weather tyres
YEARS = [2023, 2024, 2025, 2026]
MIN_RECORDED = 0.9  # share of the laps driven that must be in the data
RUNS = 1000
MIN_SHARE = 0.75  # share of a season's measured races a driver needs to be ranked
SHOWN = 10  # drivers in each season's chart

HERE = Path(__file__).parent
ASSETS = HERE.parents[2] / "docs" / "assets"


def download(year: int, circuit: str) -> None:
    try:
        openf1.race_laps(year, circuit)
        openf1.race_result(year, circuit)
    except HTTPError as error:
        if error.code != 404:
            raise


def race_report(year: int, circuit: str) -> tuple[dict, pd.DataFrame | None]:
    """One summary row, and the pace table if the race could be measured."""
    row = {"Year": year, "Race": circuit}
    try:
        raw = openf1.race_laps(year, circuit)
    except HTTPError as error:
        if error.code != 404:
            raise
        return row | {"Excluded": "no timing data"}, None
    if raw["Compound"].isin(["INTERMEDIATE", "WET"]).mean() > MAX_WET:
        return row | {"Excluded": "wet"}, None
    if len(raw) < MIN_RECORDED * raw.groupby("Driver")["LapNumber"].max().sum():
        return row | {"Excluded": "laps missing from the data"}, None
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
    table["GapPercent"] = 100 * table["Adjusted"] / row["LapSeconds"]
    teams = openf1.get("drivers", session_key=openf1.session_key(year, circuit, "Race"))
    table["Team"] = teams.set_index("name_acronym")["team_name"].reindex(table.index)
    table = table.sort_values("Adjusted").reset_index()
    table.insert(0, "Race", circuit)
    table.insert(0, "Year", year)
    return row, table


def style(ax) -> None:
    ax.set_facecolor(PAPER)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)


def plot_winners(races: pd.DataFrame, path: Path) -> None:
    rows = races.iloc[::-1].reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(8, 8.6), layout="constrained", facecolor=PAPER)
    style(ax)
    ax.axvline(0, color=INK, lw=1)
    for ahead, colour, marker, label in [(True, DARK, "o", "Winner had the quickest pace"),
                                         (False, BLUE, "D", "Another driver was quicker")]:
        part = rows[(rows["WinnerGap"] < 0) == ahead]
        ax.hlines(part.index, part["Low"], part["High"], color=colour, lw=2.5)
        ax.scatter(part["WinnerGap"], part.index, s=60, color=colour, marker=marker,
                   edgecolor=INK, linewidth=0.8, zorder=3, label=label)
    ax.set_yticks(rows.index, rows["Race"].str.replace(" Circuit", ""))
    right = rows["High"].max() + 0.08
    for i, (winner, rival) in enumerate(zip(rows["Winner"], rows["Rival"])):
        ax.text(right, i, f"{surname(winner)}\nv {surname(rival)}", va="center", fontsize=8.5, linespacing=1.1, color=INK)
    ax.set_ylim(-0.7, len(rows) - 0.3)
    ax.set_xlabel("Winner's adjusted pace against the quickest other driver, seconds per lap\n"
                  "Left of zero: the winner was quicker. Bars show 95% intervals.", color=INK)
    fig.legend(loc="outside upper left", ncols=2, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def plot_overview(races: pd.DataFrame, path: Path) -> None:
    """One dot per race, in a row per season, stacked where races would overlap."""
    years = sorted(races["Year"].unique())
    fig, ax = plt.subplots(figsize=(8, 1.2 + 1.15 * len(years)), layout="constrained", facecolor=PAPER)
    style(ax)
    ax.axvline(0, color=INK, lw=1)
    rows = races.assign(Bin=(races["WinnerGap"] / 0.03).round()).sort_values(["Year", "Bin", "WinnerGap"])
    stack = rows.groupby(["Year", "Bin"]).cumcount()
    height = rows.groupby(["Year", "Bin"])["Bin"].transform("size")
    rows["Y"] = rows["Year"].map({y: -i for i, y in enumerate(years)}) + 0.15 * (stack - (height - 1) / 2)
    clear = (rows["High"] < 0) | (rows["Low"] > 0)
    for quicker, colour, marker, label in [(True, DARK, "o", "Winner quickest"),
                                           (False, BLUE, "D", "Another driver quicker")]:
        side = (rows["WinnerGap"] < 0) == quicker
        ax.scatter(rows["WinnerGap"][side & clear], rows["Y"][side & clear], s=62, marker=marker,
                   color=colour, edgecolor=INK, linewidth=0.8, zorder=3, label=f"{label}, clearly")
        ax.scatter(rows["WinnerGap"][side & ~clear], rows["Y"][side & ~clear], s=48, marker=marker,
                   facecolor=PAPER, edgecolor=colour, linewidth=1.8, zorder=3, label=f"{label}, too close to call")
    ax.set_yticks([-i for i in range(len(years))], [str(y) for y in years], fontweight="bold")
    ax.set_ylim(-len(years) + 0.4, 0.6)
    ax.set_xlabel("Winner's adjusted pace against the quickest other driver, seconds per lap\n"
                  "Left of zero: the winner was quicker. Each mark is one race.", color=INK)
    fig.legend(loc="outside upper left", ncols=2, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def plot_seasons(season: pd.DataFrame, path: Path) -> None:
    years = sorted(season["Year"].unique())
    fig, axes = plt.subplots(-(-len(years) // 2), 2, figsize=(8, 3.1 * -(-len(years) // 2)), sharex=True,
                             squeeze=False, layout="constrained", facecolor=PAPER)
    for ax, year in zip(axes.flat, years):
        rows = season[season["Year"] == year].head(SHOWN).iloc[::-1].reset_index(drop=True)
        style(ax)
        ax.barh(rows.index, rows["GapPercent"], height=0.62, color=DARK)
        for i, value in rows["GapPercent"].items():
            ax.text(value + 0.015, i, f"{value:.2f}", va="center", fontsize=9, color=INK)
        ax.set_yticks(rows.index, rows["Driver"].map(surname))
        ax.set_title(str(year), loc="left", fontsize=11, fontweight="bold", color=INK)
    for ax in axes.flat[len(years):]:
        ax.set_visible(False)
    fig.supxlabel("Average gap to the quickest driver of each race, % of lap time", fontsize=10, color=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def summary(used: pd.DataFrame) -> pd.DataFrame:
    """How often the winner was quickest in each season, and how steady each measure is."""
    rows = []
    for label, part in [*((str(y), g) for y, g in used.groupby("Year")), ("All", used)]:
        rows.append({
            "Season": label, "Races": len(part),
            **{m: int((part[m] == part["Winner"]).sum()) for m in MEASURES},
            "ClearlyQuickest": int((part["High"] < 0).sum()), "ClearlyBeaten": int((part["Low"] > 0).sum()),
            "RawLaps": int(part["RawLaps"].sum()), "CleanLaps": int(part["CleanLaps"].sum()),
            "HalfChangeClean": part["HalfChangeClean"].mean(),
            "HalfChangeAdjusted": part["HalfChangeAdjusted"].mean(),
            "SteadierAdjusted": int((part["HalfChangeAdjusted"] < part["HalfChangeClean"]).sum()),
        })
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--years", type=int, nargs="+", default=YEARS)
    years = parser.parse_args().years

    jobs = []
    for year in years:
        sessions = openf1.get("sessions", year=year, session_name="Race")
        held = sessions[~sessions["is_cancelled"].astype(bool)].sort_values("date_start")
        jobs += [(year, circuit) for circuit in held["circuit_short_name"]]
        for circuit in held["circuit_short_name"]:
            download(year, circuit)  # one at a time, to stay within OpenF1's limit
    with ProcessPoolExecutor() as pool:
        reports = list(pool.map(race_report, *zip(*jobs)))
    races = pd.DataFrame([row for row, _ in reports])
    races.insert(1, "Round", races.groupby("Year").cumcount() + 1)
    pace = pd.concat([table for _, table in reports if table is not None], ignore_index=True)
    pace = races[["Year", "Round", "Race"]].merge(pace, on=["Year", "Race"])
    used = races[races["Excluded"].isna()].drop(columns="Excluded")

    season = pace.groupby(["Year", "Driver"])["GapPercent"].agg(GapPercent="mean", Races="size").reset_index()
    season["Quickest"] = [((used["Year"] == y) & (used["Adjusted"] == d)).sum()
                          for y, d in zip(season["Year"], season["Driver"])]
    enough = season["Races"] >= MIN_SHARE * season["Year"].map(used["Year"].value_counts())
    season = season[enough].sort_values(["Year", "GapPercent"])
    totals = summary(used)

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    for name, table in {"races": races, "pace": pace, "season": season, "summary": totals}.items():
        table.round(4).to_csv(results / f"{name}.csv", index=False)
    ASSETS.mkdir(parents=True, exist_ok=True)
    plot_overview(used, ASSETS / "race-pace.png")
    plot_winners(used[used["Year"] == max(years)], ASSETS / "race-pace-latest.png")
    plot_seasons(season, ASSETS / "race-pace-season.png")

    print(totals.round(3).T.to_string())
    print(races.loc[races["Excluded"].notna(), ["Year", "Race", "Separation", "Excluded"]].to_string(index=False))
    print(season.groupby("Year").head(SHOWN).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
