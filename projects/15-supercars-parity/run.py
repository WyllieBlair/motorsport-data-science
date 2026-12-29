"""Measure Ford against Holden and Chevrolet in Supercars, and write the tables and figure to results/.

The first run downloads 24 season pages from Wikipedia, with a pause after each.

Usage: python run.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import chi2, norm

from racelab.parity import FORD, GM, best_cars, equal_numbers, fit, raw_gap, round_scores, within_season
from racelab.supercars import FIRST, LAST, season

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "supercars-parity.png"
INK, MUTED, TEAL, SUNSET = "#001F27", "#5a636d", "#025F73", "#F2A61A"
ERAS = [(FIRST, 2012), (2013, 2022), (2023, LAST), (FIRST, LAST)]
GRID_FIGURE = SITE_FIGURE.with_name("supercars-grid.png")
CHANGES = [(2019, 5, "April cut to the Mustang's wing and undertray"), (2023, 6, "July change to its rear wing and spoiler")]
CHECKED = (2006, 2019, 2023)  # the seasons furthest from level


def plot(table: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 5.4), layout="constrained")
    ax.axhline(0, color=MUTED, lw=1)
    ax.vlines(table["Year"], table["Low"], table["High"], color=TEAL, lw=2)
    ax.scatter(table["Year"], table["Gap"], color=TEAL, s=60, zorder=3, label="Make alone, with 95% range")
    ax.scatter(table["Year"], table["Raw"], facecolor="white", edgecolor=SUNSET, lw=2, s=46, marker="D",
               zorder=4, label="Results as they finished")
    ax.set_ylabel("Ford's advantage, in finishing places", color=MUTED)
    ax.set_xticks(range(FIRST, LAST + 1, 3))
    ax.set_xlim(FIRST - 0.8, LAST + 0.8)
    ax.set_ylim(-8.6, 9)
    ax.text(0.01, 0.955, "Ford ahead", transform=ax.transAxes, va="bottom", color=INK, weight="bold")
    ax.text(0.01, 0.01, "Holden or Chevrolet ahead", transform=ax.transAxes, color=INK, weight="bold")
    ax.grid(axis="y", color="#e3e7ea", lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    fig.legend(loc="outside upper left", ncols=2, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def plot_grid(table: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 4.6), layout="constrained")
    for column, colour, marker, label in (("GMCars", SUNSET, "D", "Holden, then Chevrolet from 2023"),
                                          ("FordCars", TEAL, "o", "Ford"), ("OtherCars", MUTED, "s", "Other makes")):
        ax.plot(table["Year"], table[column], color=colour, lw=2, marker=marker, ms=6, label=label)
    ax.set_ylabel("Cars starting each race", color=MUTED)
    ax.set_xticks(range(FIRST, LAST + 1, 3))
    ax.set_ylim(-0.4, 20)
    ax.set_yticks(range(0, 21, 5))
    ax.grid(axis="y", color="#e3e7ea", lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    fig.legend(loc="outside upper left", ncols=3, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def count_cars(starters: pd.DataFrame) -> pd.DataFrame:
    """Cars of each make per race, and the wins each would have if every car were equally likely to win."""
    cars = starters.groupby(["Year", "Race", "Make"]).size().unstack(fill_value=0)
    field = cars.sum(axis=1)
    wins = starters[starters["Place"] == 1].groupby(["Year", "Make"]).size().unstack(fill_value=0)
    average, races = cars.groupby("Year").mean(), field.groupby("Year").size()
    table = pd.DataFrame({"Races": races, "FordCars": average[FORD], "GMCars": average[GM]})
    table["OtherCars"] = average.drop(columns=[FORD, GM]).sum(axis=1)
    for make, name in ((FORD, "Ford"), (GM, "GM")):
        table[f"{name}Wins"] = wins[make]
        table[f"{name}WinsByNumbers"] = (cars[make] / field).groupby("Year").sum()
    return table.reset_index()


def main() -> None:
    starters = pd.concat([season(y, retired=True) for y in range(FIRST, LAST + 1)]).dropna(subset="Team")
    places = starters.dropna(subset="Place")
    scores = round_scores(places)
    model = fit(scores)
    field = places.groupby(["Year", "Race"]).size().groupby("Year").mean()
    # In the middle of the field, one place is this much score.
    one_place = 1 / (field * norm.pdf(0))

    rows = []
    for year in field.index:
        gap, error = model.ford_gap([year])
        wins = places[(places["Year"] == year) & (places["Place"] == 1)]["Make"]
        unit = one_place[year]
        rows.append({"Year": year, "FordWins": int((wins == FORD).sum()), "GMWins": int((wins == GM).sum()),
                     "Races": len(wins), "Raw": raw_gap(scores, [year]) / unit, "Gap": gap / unit,
                     "Low": (gap - 1.96 * error) / unit, "High": (gap + 1.96 * error) / unit, "Z": gap / error})
    seasons = pd.DataFrame(rows)

    eras = []
    for first, last in ERAS:
        years = list(range(first, last + 1))
        gap, error = model.ford_gap(years)
        unit = one_place[years].mean()
        eras.append({"Seasons": f"{first} to {last}", "Raw": raw_gap(scores, years) / unit, "Gap": gap / unit,
                     "Low": (gap - 1.96 * error) / unit, "High": (gap + 1.96 * error) / unit})

    without = []
    for year in CHECKED:
        for team in sorted(scores.loc[scores["Year"] == year, "Team"].unique()):
            gap, error = fit(scores[scores["Team"] != team], model.spread).ford_gap([year])
            without.append({"Year": year, "Without": team, "Gap": gap / one_place[year], "Z": gap / error})

    weights = np.array([model.pick("Ford", y) for y in field.index])
    gaps = weights @ model.mean
    statistic = gaps @ np.linalg.solve(weights @ model.cov @ weights.T, gaps)
    summary = pd.DataFrame([{"Results": len(places), "Races": places.groupby("Year")["Race"].nunique().sum(),
                             "Drivers": places["Driver"].nunique(), "Teams": places["Team"].nunique(),
                             **{f"Spread{k}": v for k, v in model.spread.items()},
                             "AllLevelChiSquare": statistic, "AllLevelP": chi2.sf(statistic, len(gaps))}])

    grid = count_cars(starters)
    unit = one_place.mean()
    level = equal_numbers(model, scores)
    numbers = pd.DataFrame([{"Comparison": "Every car, full model", "Gap": eras[-1]["Gap"], "Low": eras[-1]["Low"],
                             "High": eras[-1]["High"]},
                            {"Comparison": "Full model, at equal numbers of cars", "Gap": level["Level"] / unit,
                             "Low": (level["Level"] - 1.96 * level["LevelError"]) / unit,
                             "High": (level["Level"] + 1.96 * level["LevelError"]) / unit},
                            {"Comparison": "Every car, as they finished", "Gap": eras[-1]["Raw"]},
                            *({"Comparison": f"Best {n} of each make, as they finished",
                               "Gap": (best_cars(scores, n) / one_place).mean()} for n in (3, 6))])
    changes = pd.DataFrame([{"Year": year, "FromRound": first, "What": what,
                             **{k: v / one_place[year] if k in ("Change", "Margin95") else v
                                for k, v in within_season(scores, year, first).items()}}
                            for year, first, what in CHANGES])
    summary["NumbersSlope"], summary["NumbersSlopeError"] = level["Slope"], level["SlopeError"]

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    for name, frame in {"seasons": seasons, "eras": pd.DataFrame(eras), "without-one-team": pd.DataFrame(without),
                        "summary": summary, "cars-on-the-grid": grid, "equal-numbers": numbers,
                        "mid-season-changes": changes}.items():
        frame.round(3).to_csv(results / f"{name}.csv", index=False)
        print(frame.round(2).to_string(index=False), end="\n\n")
    plot(seasons, SITE_FIGURE)
    plot_grid(grid, GRID_FIGURE)


if __name__ == "__main__":
    main()
