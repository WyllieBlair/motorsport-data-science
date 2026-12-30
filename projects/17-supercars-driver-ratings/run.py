"""Rate Supercars drivers as if they all had the same car, and write results/ and the figure.

Uses the same Wikipedia pages as projects/15-supercars-parity, and downloads them if they are missing.

Usage: python run.py
"""

import os
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # the tests already run one season per core

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import norm

from racelab.parity import fit, round_scores
from racelab.ratings import rate, repeats, retirement_rates, validate, with_retirements
from racelab.supercars import FIRST, LAST, results as standings, season, season_page

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "supercars-driver-ratings.png"
INK, MUTED, PURPLE = "#1b1446", "#5f5a70", "#4a2c9b"
FIRST_TEST = 2010
MIN_ROUNDS = 5  # in a season, to be rated in it


def plot(table: pd.DataFrame, path: Path) -> None:
    rows = table.iloc[::-1].reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(8, 7.5), layout="constrained")
    ax.hlines(rows.index, rows["Low"], rows["High"], color=PURPLE, lw=2)
    ax.scatter(rows["Places"], rows.index, color=PURPLE, s=60, zorder=3)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_yticks(rows.index, rows["Driver"], color=INK)
    ax.set_xlabel("Finishing places against the average driver in the same car\n(right is better, bars show 95% ranges)",
                  color=MUTED)
    ax.grid(axis="x", color="#e5e2ee", lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def score(tested: pd.DataFrame) -> dict[str, float]:
    """How well unseen teammate gaps were predicted, against two simple guesses."""
    actual, ahead = tested["Actual"], np.sign(tested["Actual"])
    miss, last = (actual - tested["Predicted"]).abs(), (actual - tested["LastYear"]).abs()
    margin = lambda gain: 1.96 * gain.std(ddof=1) / np.sqrt(len(gain))  # noqa: E731
    return {"Pairs": len(tested), "ModelPicksBetter": (ahead == np.sign(tested["Predicted"])).mean(),
            "LastYearPicksBetter": (ahead == np.sign(tested["LastYear"])).mean(), "ModelError": miss.mean(),
            "LastYearError": last.mean(), "EqualTeammatesError": actual.abs().mean(),
            "GainOnLastYear": (last - miss).mean(), "GainOnLastYearMargin95": margin(last - miss),
            "GainOnEqual": (actual.abs() - miss).mean(), "GainOnEqualMargin95": margin(actual.abs() - miss),
            "Inside80": (miss < 1.2816 * tested["Spread"]).mean()}


def main() -> None:
    starters = pd.concat([season(y, retired=True) for y in range(FIRST, LAST + 1)]).dropna(subset="Team")
    results_list = starters.dropna(subset="Place")
    scores = round_scores(results_list)
    model = fit(scores, carry_over=True)
    field = results_list.groupby(["Year", "Race"]).size().groupby("Year").mean()

    best = []
    for year in field.index:
        rounds = scores[scores["Year"] == year]["Driver"].value_counts()
        # In the middle of the field, one place is this much score.
        one_place = 1 / (field[year] * norm.pdf(0))
        rated = rate(model, sorted(rounds.index[rounds >= MIN_ROUNDS]), year).sort_values("Rating", ascending=False)
        rated["Places"] = rated["Rating"] / one_place
        rated["Low"] = (rated["Rating"] - 1.96 * rated["Error"]) / one_place
        rated["High"] = (rated["Rating"] + 1.96 * rated["Error"]) / one_place
        best.append(rated.assign(Year=year, Rank=range(1, len(rated) + 1)))
    ratings = pd.concat(best)[["Year", "Rank", "Driver", "Places", "Low", "High"]]
    current = ratings[ratings["Year"] == LAST]

    champions = pd.DataFrame([{"Year": y, "Champion": standings(season_page(y))["Driver"].iloc[0]} for y in field.index])
    champions = champions.merge(ratings, left_on=["Year", "Champion"], right_on=["Year", "Driver"]).drop(columns="Driver")
    champions["TopRated"] = ratings.loc[ratings["Rank"] == 1, "Driver"].to_numpy()

    # The same again, with cars that did not finish counted as last.
    all_scores = round_scores(with_retirements(starters))
    now = sorted(current["Driver"])
    counted = rate(fit(all_scores, carry_over=True), now, LAST).set_index("Driver")["Rating"]
    rates = retirement_rates(starters)
    comparison = current[["Rank", "Driver", "Places"]].merge(
        rates.loc[rates["Year"] == LAST, ["Driver", "Races", "Rate"]], on="Driver", how="left")
    size = starters.groupby(["Year", "Race"]).size()[LAST].mean()
    comparison["PlacesWithRetirements"] = comparison["Driver"].map(counted) * size * norm.pdf(0)
    comparison["RankWithRetirements"] = comparison["PlacesWithRetirements"].rank(ascending=False).astype(int)

    tested = pd.DataFrame([{"Ratings": "Finishes only", **score(validate(scores, FIRST_TEST))},
                           {"Ratings": "Retirements as last", **score(validate(all_scores, FIRST_TEST))}])
    makes = []
    for name, years in (("All", list(field.index)), ("2019", [2019]), ("2023", [2023])):
        gap, error = model.ford_gap(years)
        unit = (1 / (field[years] * norm.pdf(0))).mean()
        makes.append({"Seasons": name, "FordGap": gap / unit, "Low": (gap - 1.96 * error) / unit,
                      "High": (gap + 1.96 * error) / unit})

    summary = pd.DataFrame([{"Results": len(results_list), "Drivers": results_list["Driver"].nunique(),
                             **{f"Spread{k}": v for k, v in model.spread.items()}}])
    results = HERE / "results"
    results.mkdir(exist_ok=True)
    tables = {"ratings": ratings, "champions": champions, "validation": tested, "makes": pd.DataFrame(makes), "retirements": comparison,
              "retirements-repeat": repeats(rates), "summary": summary}
    for name, frame in tables.items():
        frame.round(3).to_csv(results / f"{name}.csv", index=False)
    print(current.round(1).to_string(index=False), champions.round(1).to_string(index=False),
          tables["validation"].round(3).T, summary.round(3).T, tables["makes"].round(2),
          tables["retirements"].round(2).to_string(index=False), tables["retirements-repeat"].round(2), sep="\n\n")
    plot(current, SITE_FIGURE)


if __name__ == "__main__":
    main()
