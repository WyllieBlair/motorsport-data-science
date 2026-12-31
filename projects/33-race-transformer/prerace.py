"""What was known about each 2025 and 2026 race before the start, for the interactive page.

The page loads the laps themselves from OpenF1. This writes only what OpenF1 does not have:
grid order, how far each driver was off the best qualifying lap, and recent form.

    python prerace.py
"""

import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from racelab import unfold
from racelab.openf1 import get

HERE = Path(__file__).parent
# OpenF1 is missing laps from these, so the page leaves them out.
GAPS = {(2025, "Miami Grand Prix"), (2025, "Bahrain Grand Prix"), (2026, "Japanese Grand Prix"), (2026, "Dutch Grand Prix")}
SITE = HERE.parents[1] / "docs" / "race-futures"


def main():
    db = sqlite3.connect(Path(unfold.__file__).parents[2] / "data" / "f1.sqlite")
    dates = dict(db.execute("SELECT race_id, date FROM races"))
    numbers = {(r, d): n for r, d, n in db.execute("SELECT race_id, driver_id, car_number FROM results WHERE session = 'race'")}
    out = []
    for race in unfold.load(db, 2025, 2026):
        if (race.year, race.name) in GAPS:
            continue
        sessions = get("sessions", year=race.year, session_name="Race")
        day = pd.Timestamp(dates[race.race_id])
        starts = pd.to_datetime(sessions["date_start"], format="ISO8601", utc=True).dt.tz_localize(None)
        near = sessions[(starts - day).abs() < pd.Timedelta(days=1.6)]
        if len(near) != 1:
            print("no session", race.year, race.name, len(near))
            continue
        out.append({"key": int(near["session_key"].iloc[0]), "year": race.year, "name": race.name, "circuit": race.circuit,
                    "pole": race.pole, "laps": race.laps, "cars": [
                        [int(numbers[race.race_id, d]), None if np.isnan(q) else round(float(q), 5), round(float(f), 4), round(float(t), 4)]
                        for d, q, f, t in zip(race.drivers, race.quali, race.driver_form, race.team_form)]})
    SITE.mkdir(parents=True, exist_ok=True)
    (SITE / "races.json").write_text("[\n" + ",\n".join(json.dumps(r, separators=(",", ":")) for r in out) + "\n]\n")
    print(len(out), "races")


if __name__ == "__main__":
    main()
