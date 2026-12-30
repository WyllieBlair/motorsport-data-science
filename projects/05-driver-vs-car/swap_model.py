"""Save what the driver swap page needs: this season's cars and drivers, and how unsure each is.

Writes docs/driver-swap/model.json. Needs the database, and builds it if it is missing.

Usage: python swap_model.py
"""

import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from racelab.drivers import fit, race_pace
from racelab.results_db import DATABASE, build

SITE_MODEL = Path(__file__).parents[2] / "docs" / "driver-swap" / "model.json"
FIRST, LAST, MIN_RACES = 2006, 2026, 5


def swap_model(pace: pd.DataFrame, year: int = LAST) -> dict:
    """Race pace of each car and driver of one season, in percent of lap time, with their shared doubt."""
    effects, season = fit(pace, steps=True), pace[pace["Year"] == year]
    races = season.groupby(["Driver", "Team", "Name"]).size().rename("Races").reset_index()
    races = races[races["Races"] >= MIN_RACES].sort_values("Races", ascending=False).drop_duplicates("Driver")
    teams, names = sorted(races["Team"].unique()), effects.names
    cars = [((names["Part"] == "Car") & (names["Key"] == t) & (names["Year"] == year)).to_numpy(float) for t in teams]
    drivers = [effects.driver(d, year) for d in races["Driver"]]
    weights = np.array(cars + drivers)
    # Only differences matter, so measure cars and drivers against their own averages.
    weights[:len(teams)] -= weights[:len(teams)].mean(axis=0)
    weights[len(teams):] -= weights[len(teams):].mean(axis=0)
    cov = weights @ effects.cov @ weights.T
    values, vectors = np.linalg.eigh(cov)
    root = vectors * np.sqrt(np.clip(values, 0, None))
    mean = weights @ effects.mean
    return {
        "season": year, "from": int(pace["Year"].min()), "sessions": len(pace),
        "teams": [{"id": t, "gap": round(float(m), 4)} for t, m in zip(teams, mean)],
        "drivers": [{"id": d.Driver, "name": d.Name, "team": d.Team, "races": int(d.Races), "gap": round(float(m), 4)}
                    for d, m in zip(races.itertuples(), mean[len(teams):])],
        "root": root[:, values > 1e-9].round(4).tolist(),
        "weekend": round(effects.spread["Weekend"], 4), "noise": round(effects.spread["Noise"], 4),
    }


def main() -> None:
    db = sqlite3.connect(DATABASE) if DATABASE.exists() else build()
    model = swap_model(race_pace(db, FIRST, LAST))
    names = dict(db.execute("SELECT constructor_id, name FROM constructors"))
    for team in model["teams"]:
        team["name"] = names[team["id"]]
    SITE_MODEL.parent.mkdir(exist_ok=True)
    SITE_MODEL.write_text(json.dumps(model, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(pd.DataFrame(model["teams"]).to_string(), pd.DataFrame(model["drivers"]).to_string(), model["weekend"], model["noise"], sep="\n")


if __name__ == "__main__":
    main()
