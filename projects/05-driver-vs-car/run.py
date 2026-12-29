"""Split qualifying pace into driver and car, and write the tables and figure to results/.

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

from racelab.drivers import against_group, car_share, fit, qualifying_gaps, validate
from racelab.results_db import DATABASE, build

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "driver-vs-car.png"
INK, MUTED, TEAL = "#001F27", "#5a636d", "#025F73"
FIRST, LAST = 2006, 2026  # knockout qualifying began in 2006
FIRST_TEST = 2012
ERAS = [(2006, 2013), (2014, 2021), (2022, 2026)]
MIN_SESSIONS = 20


def plot(table: pd.DataFrame, path: Path) -> None:
    rows = table.iloc[::-1].reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(8, 7), layout="constrained")
    ax.hlines(rows.index, rows["Low"], rows["High"], color=TEAL, lw=2)
    ax.scatter(rows["Gap"], rows.index, color=TEAL, s=60, zorder=3)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_yticks(rows.index, rows["Name"], color=INK)
    ax.set_xlabel("Percent of lap time against this group's average (left is quicker, bars show 95% ranges)",
                  color=MUTED)
    ax.grid(axis="x", color="#e3e7ea", lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def main() -> None:
    db = sqlite3.connect(DATABASE) if DATABASE.exists() else build()
    gaps = qualifying_gaps(db, FIRST, LAST)
    points = pd.read_sql("SELECT year AS Year, driver_id AS Driver, points AS Points FROM driver_standings", db)

    effects = fit(gaps)
    spreads = [{"Seasons": f"{FIRST} to {LAST}", **effects.spread, "CarShare": car_share(effects.spread)}]
    for first, last in ERAS:
        spread = fit(gaps[gaps["Year"].between(first, last)]).spread
        spreads.append({"Seasons": f"{first} to {last}", **spread, "CarShare": car_share(spread)})

    names = dict(zip(gaps["Driver"], gaps["Name"]))
    sessions = gaps["Driver"].value_counts()
    current = [d for d in gaps.loc[gaps["Year"] == LAST, "Driver"].unique() if sessions[d] >= MIN_SESSIONS]
    drivers = against_group(effects, current).sort_values("Gap")
    drivers["Name"], drivers["Sessions"] = drivers["Driver"].map(names), drivers["Driver"].map(sessions)
    drivers["Low"], drivers["High"] = drivers["Gap"] - 1.96 * drivers["Error"], drivers["Gap"] + 1.96 * drivers["Error"]

    tested = validate(gaps, points, FIRST_TEST)
    split = tested[tested["PointsA"] != tested["PointsB"]]
    ahead = np.sign(split["Actual"])
    miss = (tested["Actual"] - tested["Predicted"]).abs()
    level = tested["Actual"].abs()
    scores = pd.DataFrame([{
        "Pairs": len(tested), "PairsWithDifferentPoints": len(split),
        "ModelPicksQuicker": (ahead == np.sign(split["Predicted"])).mean(),
        "PointsPicksQuicker": (ahead == np.sign(split["PointsB"] - split["PointsA"])).mean(),
        "ModelError": miss.mean(), "EqualTeammatesError": level.mean(),
        "Improvement": (level - miss).mean(),
        "Margin95": 1.96 * (level - miss).std(ddof=1) / np.sqrt(len(tested)),
        "Inside80": (miss < 1.2816 * tested["Spread"]).mean(),
    }])

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    for name, frame in {"spreads": pd.DataFrame(spreads), "drivers": drivers, "validation": scores}.items():
        frame.round(4).to_csv(results / f"{name}.csv", index=False)
        print(frame.round(3).to_string(index=False), end="\n\n")
    print(len(gaps), "laps,", gaps["Driver"].nunique(), "drivers")
    plot(drivers, SITE_FIGURE)


if __name__ == "__main__":
    main()
