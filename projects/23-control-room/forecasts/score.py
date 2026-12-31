"""Score every frozen forecast made so far, and count the races that never got one.

Usage: python score.py 2027
Writes results/before-<year>.csv and results/during-<year>.csv.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from racelab import openf1

HERE = Path(__file__).parent
MADE = HERE / "made"
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"  # as in forecast.py, one for each place on the grid


def score_before(forecast: dict, result: pd.DataFrame) -> dict:
    """One race, among the cars that finished. Lower is better for all but `InRange`.

    The saved simulated races are ranked again among the cars that finished, so a retirement
    elsewhere doesn't count as an error.
    """
    cars = pd.DataFrame(forecast["cars"]).merge(result, left_on="driver", right_on="Driver")
    podium = ((cars["podium"] - cars["Position"].le(3)) ** 2).mean()
    cars = cars[cars["Finished"]]
    actual = cars["Position"].rank()
    letters = [LETTERS[grid - 1] for grid in cars["grid"]]
    ranks = np.array([[order.index(car) for car in letters] for order in forecast["orders"]]).argsort(axis=1).argsort(axis=1) + 1
    low, high = np.percentile(ranks, [10, 90], axis=0)
    return {
        "PlacesOut": (pd.Series(ranks.mean(axis=0), cars.index).rank(method="first") - actual).abs().mean(),
        "Grid": (cars["grid"].rank() - actual).abs().mean(),
        "InRange": ((actual >= low) & (actual <= high)).mean(),
        "PodiumError": podium, "Cars": len(cars),
    }


def before(year: int, finished: list[str], folder: Path = MADE) -> pd.DataFrame:
    """Every finished race. Those with no forecast, or one made too late, count as missed."""
    made = {f["race"]: f for path in sorted((folder / str(year)).glob("*-before.json"))
            if (f := json.loads(path.read_text(encoding="utf-8")))}
    rows = []
    for circuit in finished:
        forecast = made.get(f"{year} {circuit}")
        on_time = forecast is not None and pd.Timestamp(forecast["made"]) < pd.Timestamp(forecast["starts"])
        rows.append({"Race": f"{year} {circuit}", "Forecast": "made" if on_time else "missed",
                     **(score_before(forecast, openf1.race_result(year, circuit)) if on_time else {})})
    return pd.DataFrame(rows)


def during(year: int, folder: Path = MADE) -> pd.DataFrame:
    """Average places out of each version, for each race that was replayed."""
    files = sorted((folder / str(year)).glob("*-during.csv"))
    if not files:
        return pd.DataFrame()
    rows = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    rows["Race"] = rows["Year"].astype(str) + " " + rows["Circuit"]
    table = (rows["Forecast"] - rows["Actual"]).abs().groupby([rows["Race"], rows["Version"]]).mean().unstack()
    table["RunningOrder"] = (rows["Now"] - rows["Actual"]).abs().groupby(rows["Race"]).mean()
    return table.reset_index().rename_axis(columns=None)


def main() -> None:
    year = int(sys.argv[1]) if len(sys.argv) > 1 else 2027
    openf1.cache_path("sessions", year=year, session_name="Race").unlink(missing_ok=True)
    sessions = openf1.get("sessions", year=year, session_name="Race").sort_values("date_start")
    over = pd.to_datetime(sessions["date_end"], utc=True) < pd.Timestamp.now(tz="UTC")
    finished = sessions.loc[over & ~sessions["is_cancelled"].eq(True), "circuit_short_name"].tolist()
    if not finished:
        raise SystemExit(f"No {year} race has finished yet.")
    (HERE / "results").mkdir(exist_ok=True)
    ahead = before(year, finished)
    for name, table in {"before": ahead, "during": during(year)}.items():
        table.round(3).to_csv(HERE / "results" / f"{name}-{year}.csv", index=False)
        print(f"\n{name}\n{table.round(3).to_string(index=False)}")
        if len(table):
            print("Average:", table.mean(numeric_only=True).round(2).to_dict())
    print("Missed:", int((ahead["Forecast"] == "missed").sum()), "of", len(finished))


if __name__ == "__main__":
    main()
