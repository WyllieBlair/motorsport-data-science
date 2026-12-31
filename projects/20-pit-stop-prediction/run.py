"""Train the pit stop model on past seasons and test it on seasons it has not seen.

Writes tables to results/ and the figures to docs/assets/.

Usage: python ../23-control-room/pit-wall/fetch.py && python run.py
       python run.py --develop   # 2023 and 2024 only, which is how the settings were chosen
"""

import argparse
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.charts import BLUE, DARK, GRID, INK, PALE, PAPER, shades, surname
from racelab.stops import (AHEAD, GROUPS, INPUTS, Model, add_age_share, caught, log_loss, methods, network,
                           season_rows, trees, usual_stints)

DEVELOP = (2023, 2024)
TEST = {2025: (2023, 2024), 2026: (2023, 2024, 2025)}  # each season is predicted from the ones before it
CLOSE = 3.5  # seconds between two cars, as in the undercut analysis
SWAPS = 2000  # resamples of whole races, for the intervals
SIMPLE, BEST = "Tyre age rule", "Machine learning"

HERE = Path(__file__).parent
ASSETS = HERE.parents[1] / "docs" / "assets"


def predict(past: pd.DataFrame, later: pd.DataFrame, models: dict) -> pd.DataFrame:
    """`later` with one column of chances for each model, all fitted on `past`."""
    usual = usual_stints(past)
    past, later = add_age_share(past, usual), add_age_share(later, usual)
    return later.assign(**{name: model.fit(past, past["Stop"]).predict_proba(later)[:, 1]
                           for name, model in models.items()})


def score(table: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    return pd.DataFrame({name: {
        "LogLoss": log_loss(table["Stop"], table[name].to_numpy()).mean(),
        "AlarmsRight": caught(table["Stop"], table[name].to_numpy()),
        "MeanChance": table[name].mean(),
    } for name in names}).T.assign(StopRate=table["Stop"].mean(), Rows=len(table), Races=table["Race"].nunique())


def gains(table: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    """How much better the full model is than each other one, resampling whole races."""
    rng = np.random.default_rng(0)
    races = [rows for _, rows in table.groupby("Race")]
    picks = [pd.concat([races[i] for i in rng.integers(len(races), size=len(races))]) for _ in range(SWAPS // 10)]
    found = {}
    for name in names[:-1]:
        saved = (log_loss(table["Stop"], table[name].to_numpy()) - log_loss(table["Stop"], table[BEST].to_numpy()))
        by_race = pd.Series(saved).groupby(table["Race"].to_numpy()).agg(["sum", "size"])
        chosen = by_race.to_numpy()[rng.integers(len(by_race), size=(SWAPS, len(by_race)))].sum(axis=1)
        low, high = np.percentile(chosen[:, 0] / chosen[:, 1], [2.5, 97.5])
        extra = [caught(p["Stop"], p[BEST].to_numpy()) - caught(p["Stop"], p[name].to_numpy()) for p in picks]
        found[name] = {"LogLossSaved": saved.mean(), "Low": low, "High": high,
                       "RacesBetter": (by_race["sum"] > 0).sum(), "Races": len(by_race),
                       "ExtraRightLow": np.percentile(extra, 2.5), "ExtraRightHigh": np.percentile(extra, 97.5)}
    return pd.DataFrame(found).T


def who_first(table: pd.DataFrame, names: list[str]) -> pd.Series:
    """Of two cars running close together where only one stops soon, how often each model picks it."""
    near = table[table["GapAhead"] <= CLOSE]
    pairs = near.merge(table, left_on=["Race", "Lap", "CarAhead"], right_on=["Race", "Lap", "Driver"],
                       suffixes=("", "Rival"))
    pairs = pairs[pairs["Stop"] != pairs["StopRival"]]
    share = {}
    for name in names:
        edge = pairs[name] - pairs[f"{name}Rival"]
        share[name] = np.where(edge == 0, 0.5, (edge > 0) == pairs["Stop"]).mean()
    return pd.Series(share | {"Pairs": len(pairs)})


def worth(seasons: dict[int, pd.DataFrame]) -> pd.DataFrame:
    """How much worse the model gets when refitted without each group of inputs, on 2023 and 2024."""
    first, second = (seasons[y] for y in DEVELOP)

    def loss(inputs: list[str]) -> float:
        out = [predict(a, b, {BEST: Model(trees(2) + network(2), inputs)}) for a, b in ((first, second), (second, first))]
        both = pd.concat(out)
        return log_loss(both["Stop"], both[BEST].to_numpy()).mean()

    full = loss(INPUTS)
    return pd.DataFrame({"LogLossAdded": {
        group: loss([i for i in INPUTS if i not in columns]) - full for group, columns in GROUPS.items()
    }}).sort_values("LogLossAdded", ascending=False)


def style(ax, axis: str = "y") -> None:
    ax.set_facecolor(PAPER)
    ax.grid(axis=axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)


def save(fig, name: str) -> None:
    fig.savefig(ASSETS / name, dpi=200, facecolor=PAPER)
    plt.close(fig)


def plot_race(rows: pd.DataFrame, narrow: bool = False) -> None:
    """The chance for every car on every lap of one race, with the real stops marked."""
    order = rows.groupby("Driver").agg(Laps=("Lap", "max"), Place=("Position", "last"))
    order = order.sort_values(["Laps", "Place"], ascending=[False, True]).index
    laps = np.arange(1, rows["Lap"].max() + 1)
    grid = rows.pivot(index="Driver", columns="Lap", values=BEST).reindex(index=order, columns=laps)
    fig, ax = plt.subplots(figsize=(9, 6.2), layout="constrained", facecolor=PAPER)
    ax.set_facecolor(PAPER)
    colours = shades(PALE, DARK, INK)
    image = ax.pcolormesh(np.append(laps, laps[-1] + 1) - 0.5, np.arange(len(order) + 1) - 0.5, 100 * grid,
                          cmap=colours, vmin=0, vmax=60, edgecolor=PAPER, lw=0.1 if narrow else 0.4)
    stops = rows[rows["NextLap"]]
    ax.scatter(stops["Lap"] + 1, [order.get_loc(d) for d in stops["Driver"]], color=BLUE, edgecolor=INK,
               lw=0.8, s=46, zorder=3, label="A real pit stop")
    ax.set_yticks(range(len(order)), [surname(d) for d in order])
    ax.invert_yaxis()
    ax.set_xlabel("Lap of the race", color=INK)
    missing = [n for n in laps if grid[n].notna().sum() < 3]
    ax.text(np.mean(missing), (len(order) - 1) / 2, "Race stopped", rotation=90, fontsize=9 if narrow else 10, ha="center", va="center", color=INK)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    bar = fig.colorbar(image, ax=ax, extend="max", **({"orientation": "horizontal", "aspect": 30} if narrow else {"shrink": 0.6}), ticks=[0, 20, 40, 60], format="%d%%")
    bar.set_label(f"The model's chance of a stop within {AHEAD} laps", color=INK)
    bar.outline.set_visible(False)
    bar.ax.tick_params(length=0, colors=INK)
    fig.legend(loc="outside upper left", frameon=False, labelcolor=INK)
    save(fig, "pit-stop-prediction.png")


def plot_scores(scores: pd.DataFrame, rate: float) -> None:
    fig, ax = plt.subplots(figsize=(8, 3.4), layout="constrained", facecolor=PAPER)
    style(ax, "x")
    values = 100 * scores["AlarmsRight"]
    ax.barh(values.index, values, color=[DARK] * (len(values) - 1) + [BLUE], height=0.6)
    for i, value in enumerate(values):
        ax.text(value + 0.7, i, f"{value:.0f}%", va="center", color=INK, fontweight="bold")
    ax.axvline(100 * rate, color=INK, lw=1, ls=(0, (4, 3)))
    ax.annotate("Guessing", (100 * rate, 1), xycoords=("data", "axes fraction"), xytext=(0, 3),
                textcoords="offset points", ha="center", color=INK)
    ax.invert_yaxis()
    ax.set_xticks([0, 10, 20, 30, 40], ["0%", "10%", "20%", "30%", "40%"])
    ax.set_xlabel("Warnings that were right, with the same number of warnings each", color=INK)
    save(fig, "pit-stop-prediction-scores.png")


def calibration(table: pd.DataFrame) -> pd.DataFrame:
    bands = pd.cut(table[BEST], [0, 0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.6, 1])
    return table.groupby(bands, observed=True).agg(Rows=("Stop", "size"), Predicted=(BEST, "mean"), Real=("Stop", "mean"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--develop", action="store_true")
    develop = parser.parse_args().develop
    warnings.filterwarnings("ignore", message="Stochastic Optimizer")  # the network stops after a fixed time on purpose

    plan = {2024: (2023,), 2023: (2024,)} if develop else TEST
    seasons = {y: season_rows(y) for y in (DEVELOP if develop else (*DEVELOP, *TEST))}
    names = list(methods())
    tested = pd.concat([predict(pd.concat([seasons[y] for y in past], ignore_index=True), seasons[year], methods())
                        for year, past in plan.items()], ignore_index=True)

    parts = {str(year): rows for year, rows in tested.groupby("Year")} | {"Both": tested}
    scores = pd.concat({part: score(rows, names) for part, rows in parts.items()}, names=["Season", "Method"])
    better = pd.concat({part: gains(rows, names) for part, rows in parts.items()}, names=["Season", "Against"])
    first = pd.DataFrame({part: who_first(rows, names) for part, rows in parts.items()}).T.rename_axis("Season")
    quiet = tested[~tested["SafetyCar"] & ~tested["VirtualSafetyCar"] & (tested["StopsLast3"] == 0)]
    situations = pd.concat({
        "Safety car or virtual": score(tested[tested["SafetyCar"] | tested["VirtualSafetyCar"]], names),
        "Green, somebody just stopped": score(tested[~tested["SafetyCar"] & ~tested["VirtualSafetyCar"]
                                                     & (tested["StopsLast3"] > 0)], names),
        "Green, nobody just stopped": score(quiet, names),
    }, names=["Situation", "Method"])
    trust = calibration(tested)
    by_race = tested.groupby("Race").apply(
        lambda r: log_loss(r["Stop"], r[SIMPLE].to_numpy()).mean() - log_loss(r["Stop"], r[BEST].to_numpy()).mean(),
        include_groups=False).sort_values()
    for table in (scores, better, first, situations, trust, by_race):
        print(table.round(3).to_string(), end="\n\n")
    if develop:
        return

    typical = by_race.index[len(by_race) // 2]  # the middle race, so the chart is not a lucky pick
    print("Race drawn:", typical)
    groups = worth(seasons)
    print(groups.round(4).to_string())

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    scores.round(4).to_csv(results / "scores.csv")
    better.round(4).to_csv(results / "gains.csv")
    first.round(4).to_csv(results / "who-first.csv")
    situations.round(4).to_csv(results / "situations.csv")
    trust.round(4).to_csv(results / "calibration.csv")
    by_race.rename("LogLossSaved").round(4).to_csv(results / "races.csv")
    groups.round(4).to_csv(results / "inputs.csv")
    drawn = tested.loc[tested["Race"] == typical, ["Driver", "Lap", "Position", "NextLap", BEST]]
    drawn.round(4).to_csv(results / "race-drawn.csv", index=False)
    plot_race(drawn)
    plot_scores(scores.loc["Both"], tested["Stop"].mean())


if __name__ == "__main__":
    main()
