"""Measure how much the starting place matters at the Bathurst 1000, and write results/ and the figure.

The first run downloads 28 race pages from Wikipedia, with a pause after each.

Usage: python run.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.startplace import add_gap, bootstrap, compare, fit_both, fit_power, leave_one_out, win_chance
from racelab.supercars import LAST, bathurst

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "bathurst-grid.png"
INK, MUTED, TEAL, SUNSET = "#001F27", "#5a636d", "#025F73", "#F2A61A"
FIRST = 1999
ERAS = [(FIRST, 2008), (2009, 2017), (2018, LAST), (FIRST, LAST)]
FIELD = 26  # a typical recent field
ZONES = [0, 1, 5, 10, 15, 20, 99]
NAMES = ["Pole", "2 to 5", "6 to 10", "11 to 15", "16 to 20", "21 or lower"]
DRAWS, SEED = 4000, 1


def plot(cars: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 5), layout="constrained")
    others, winners = cars[cars["Place"].isin([2, 3])], cars[cars["Place"] == 1]
    ax.scatter(others["Year"], others["Grid"], facecolor="white", edgecolor=SUNSET, lw=2, s=46, marker="D",
               label="Second and third")
    ax.scatter(winners["Year"], winners["Grid"], color=TEAL, s=80, zorder=3, label="Winner")
    for row in winners[winners["Grid"] >= 15].itertuples():
        ax.annotate(row.Drivers.split(" / ")[0].split()[-1], (row.Year, row.Grid), (0, -17),
                    textcoords="offset points", ha="center", color=INK, fontsize=9)
    ax.set_ylim(cars.loc[cars["Place"] <= 3, "Grid"].max() + 3, 0)
    ax.set_yticks([1, 5, 10, 15, 20, 25])
    ax.set_xticks(range(FIRST, LAST + 1, 3))
    ax.set_ylabel("Starting place", color=MUTED)
    ax.grid(axis="y", color="#e3e7ea", lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    fig.legend(*(x[::-1] for x in ax.get_legend_handles_labels()), loc="outside upper left", ncols=2, frameon=False,
               labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def main() -> None:
    races = [add_gap(bathurst(y)) for y in range(FIRST, LAST + 1)]
    cars = pd.concat(races)
    rng = np.random.default_rng(SEED)

    eras = []
    for first, last in ERAS:
        chosen = [r for r in races if first <= r["Year"].iloc[0] <= last]
        power, spread = fit_power(chosen), bootstrap(chosen, DRAWS, rng)
        low, high = np.quantile(spread, [0.025, 0.975])
        eras.append({"Races": f"{first} to {last}", "Power": power, "Low": low, "High": high,
                     **{f"Win{g}": win_chance(FIELD, power)[g - 1] for g in (1, 2, 5, 10, 20)},
                     "PoleLow": win_chance(FIELD, low)[0], "PoleHigh": win_chance(FIELD, high)[0]})

    zone = pd.cut(cars["Grid"], ZONES, labels=NAMES)
    place = cars["Place"]
    zones = cars.assign(Win=place == 1, Podium=place <= 3, TopTen=place <= 10, Finished=place.notna()).groupby(
        zone, observed=True).agg(Starts=("Win", "size"), Wins=("Win", "sum"), Podium=("Podium", "mean"),
                                 TopTen=("TopTen", "mean"), Finished=("Finished", "mean")).reset_index()

    tested = leave_one_out(races)
    gain = tested["Equal"] - tested["Model"]
    validation = pd.DataFrame([{"Races": len(tested), "ModelLogLoss": tested["Model"].mean(),
                                "EqualLogLoss": tested["Equal"].mean(), "Improvement": gain.mean(),
                                "Margin95": 1.96 * gain.std(ddof=1) / np.sqrt(len(gain)),
                                "RacesImproved": int((gain > 0).sum())}])
    (power, pace), drawn = fit_both(races, 2000, rng)
    low, high = np.quantile(drawn, [0.025, 0.975], axis=0)
    # Between two cars with the same qualifying time, how much likelier the one ahead on the grid is to win.
    speed = pd.DataFrame([{"Power": power, "PowerLow": low[0], "PowerHigh": high[0], "Pace": pace, "PaceLow": low[1],
                           "PaceHigh": high[1], "PoleOverTenth": 10**power, "PoleOverTenthLow": 10 ** low[0],
                           "PoleOverTenthHigh": 10 ** high[0], "TenthPercentQuicker": np.exp(pace / 10)}])
    models = compare(races)
    gain = models["Grid"] - models["Pace"]
    versus = pd.DataFrame([{**{f"{k}LogLoss": models[k].mean() for k in ("Equal", "Grid", "Pace", "Both")},
                            "PaceOverGrid": gain.mean(), "Margin95": 1.96 * gain.std(ddof=1) / np.sqrt(len(gain))}])
    winners = cars.loc[place == 1, ["Year", "Grid", "Gap", "Drivers", "Team"]]

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    for name, frame in {"eras": pd.DataFrame(eras), "zones": zones, "validation": validation, "speed": speed, "speed-validation": versus,
                        "winners": winners}.items():
        frame.round(3).to_csv(results / f"{name}.csv", index=False)
        print(frame.round(3).to_string(index=False), end="\n\n")
    print(len(cars), "starts,", int(cars["SentBack"].sum()), "sent to the back")
    plot(cars, SITE_FIGURE)


if __name__ == "__main__":
    main()
