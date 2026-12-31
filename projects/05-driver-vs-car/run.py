"""Split qualifying and race pace into driver and car, and write the tables and figure to results/.

Needs the database from projects/01-results-database, and builds it if it is missing.

Usage: python run.py [--workers 4]
"""

import argparse
import sqlite3
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.drivers import (against_group, car_share, fit, qualifying_gaps, race_pace, race_places,
                             share_ranges, single_race_shares, teammate_gaps, validate)
from racelab.jolpica import dump
from racelab.results_db import DATABASE, build

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "driver-vs-car.png"
OTHER_PACE = HERE.parent / "04-tyres-and-race-pace" / "race-pace" / "results" / "pace.csv"
INK, MUTED, DARK, RED = "#111111", "#666666", "#404040", "#ed2024"
FIRST, LAST = 2006, 2026  # knockout qualifying began in 2006
FIRST_TEST = 2012
ERAS = [(FIRST, LAST), (2006, 2013), (2014, 2021), (2022, 2026)]
MIN_SESSIONS = 20


MEASURES = {"Qualifying gap": qualifying_gaps, "Race pace": race_pace, "Race finish": race_places}


def plot(table: pd.DataFrame, path: Path) -> None:
    """Both measures of each driver, quickest at the top."""
    order = table.groupby("Name")["Gap"].mean().sort_values(ascending=False).index
    fig, ax = plt.subplots(figsize=(8, 9), layout="constrained")
    for (measure, label), shift, colour in zip((("Race pace", "Race"), ("Qualifying gap", "Qualifying")),
                                               (0.16, -0.16), (DARK, RED)):
        rows = table[table["Measure"] == measure].set_index("Name").loc[order]
        at = np.arange(len(rows)) + shift
        ax.hlines(at, rows["Low"], rows["High"], color=colour, lw=2, alpha=0.6)
        ax.scatter(rows["Gap"], at, color=colour, s=42, zorder=3, label=label)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_yticks(range(len(order)), order, color=INK)
    ax.set_ylim(-0.7, len(order) - 0.3)
    ax.set_xlabel("Percent of lap time against this group's average (left is quicker, bars show 95% ranges)",
                  color=MUTED)
    ax.grid(axis="x", color="#e5e2ee", lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1), ncols=2, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def era(job: tuple[str, pd.DataFrame, int, int]) -> dict:
    """Where the differences come from in one stretch of seasons, with 95% ranges."""
    measure, gaps, first, last = job
    found = fit(gaps[gaps["Year"].between(first, last)], doubt=True)
    row = {"Measure": measure, "Seasons": f"{first} to {last}", **found.spread, "CarShare": car_share(found.spread)}
    row["CarShareLow"], row["CarShareHigh"] = share_ranges(found, car_share)
    for name, share in single_race_shares(found.spread).items():
        row[name] = share
        row[f"{name}Low"], row[f"{name}High"] = share_ranges(found, lambda s, n=name: single_race_shares(s)[n])
    return row


def test(job: tuple[str, pd.DataFrame, pd.DataFrame, bool]) -> dict:
    measure, gaps, points, steps = job
    return {"Measure": measure, "Careers": "Changing" if steps else "Flat",
            **score(validate(gaps, points, FIRST_TEST, steps))}


def today(measure: str, gaps: pd.DataFrame) -> pd.DataFrame:
    """The latest level of each driver of the last season, in equal cars."""
    names, sessions = dict(zip(gaps["Driver"], gaps["Name"])), gaps["Driver"].value_counts()
    current = [d for d in gaps.loc[gaps["Year"] == LAST, "Driver"].unique() if sessions[d] >= MIN_SESSIONS]
    changing = fit(gaps, steps=True)
    drivers = against_group(changing, current).sort_values("Gap")
    # Twice the gain in log likelihood is about 4 or more once in 40 times by chance.
    print(measure, "with changing careers:", changing.spread, "log likelihood gain", fit(gaps).loss - changing.loss)
    return drivers.assign(Measure=measure, Name=drivers["Driver"].map(names),
                          Sessions=drivers["Driver"].map(sessions), Low=drivers["Gap"] - 1.96 * drivers["Error"],
                          High=drivers["Gap"] + 1.96 * drivers["Error"])


def agreement(pace: pd.DataFrame) -> float:
    """Correlation of season teammate gaps with project 02, which also adjusts for tyres and traffic."""
    other = pd.read_csv(OTHER_PACE)
    short = dump("driver", ["reference", "abbreviation"]).set_index("reference")["abbreviation"]
    other = other.rename(columns={"Driver": "Short"})[["Year", "Round", "Short", "GapPercent"]]
    both = pace.assign(Short=pace["Driver"].map(short)).merge(other, on=["Year", "Round", "Short"])
    both = both[both.groupby(["Race", "Team"])["Team"].transform("size") == 2]
    ours, theirs = teammate_gaps(both), teammate_gaps(both.assign(Gap=both["GapPercent"]))
    print(len(ours), "teammate pairs also in project 02")
    return float(np.corrcoef(ours["Gap"], theirs["Gap"])[0, 1])


def score(tested: pd.DataFrame) -> dict[str, float]:
    """How well the model predicted unseen seasons, against two simple guesses."""
    split = tested[(tested["PointsA"] != tested["PointsB"]) & (tested["Actual"] != 0)]
    ahead = np.sign(split["Actual"])
    miss = (tested["Actual"] - tested["Predicted"]).abs()
    level = tested["Actual"].abs()
    return {
        "Pairs": len(tested), "PairsCompared": len(split),
        "ModelPicksQuicker": (ahead == np.sign(split["Predicted"])).mean(),
        "PointsPicksQuicker": (ahead == np.sign(split["PointsB"] - split["PointsA"])).mean(),
        "ModelError": miss.mean(), "EqualTeammatesError": level.mean(),
        "Improvement": (level - miss).mean(),
        "Margin95": 1.96 * (level - miss).std(ddof=1) / np.sqrt(len(tested)),
        "Inside80": (miss < 1.2816 * tested["Spread"]).mean(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    db = sqlite3.connect(DATABASE) if DATABASE.exists() else build()
    data = {name: load(db, FIRST, LAST) for name, load in MEASURES.items()}
    points = pd.read_sql("SELECT year AS Year, driver_id AS Driver, points AS Points FROM driver_standings", db)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        spreads = pool.map(era, [(name, gaps, *seasons) for name, gaps in data.items() for seasons in ERAS])
        scores = pool.map(test, [(name, gaps, points, steps) for steps in (True, False)
                                 for name, gaps in data.items() if not (steps and name == "Race finish")])
        spreads, scores = pd.DataFrame(spreads), pd.DataFrame(scores)
    drivers = pd.concat([today(name, data[name]) for name in ("Qualifying gap", "Race pace")])
    drivers = drivers[drivers.groupby("Driver")["Driver"].transform("size") == 2]
    print(f"Agreement with project 02: {agreement(data['Race pace']):.2f}")

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    for name, frame in {"spreads": spreads, "drivers": drivers, "validation": scores}.items():
        frame.round(4).to_csv(results / f"{name}.csv", index=False)
        print(frame.round(3).to_string(index=False), end="\n\n")
    for name, gaps in data.items():
        print(name, len(gaps), "results by", gaps["Driver"].nunique(), "drivers")
    plot(drivers, SITE_FIGURE)


if __name__ == "__main__":
    main()
