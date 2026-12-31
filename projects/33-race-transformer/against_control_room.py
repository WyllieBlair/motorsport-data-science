"""The model against the strategy control room, on the same cars at the same points of the same races.

    python against_control_room.py
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from racelab.openf1 import get

HERE = Path(__file__).parent
COLUMNS = ["ModelMean", "ModelMiddle", "Room", "Order"]


def main():
    mine = pd.read_csv(HERE / "results" / "test.csv")
    room = pd.read_csv(HERE.parent / "23-control-room" / "live-race" / "results" / "forecasts.csv")
    races = {(r["year"], r["name"]): r for r in json.loads((HERE.parents[1] / "docs" / "race-futures" / "races.json").read_text())}
    names = {}
    for year in (2025, 2026):
        sessions = get("sessions", year=year, session_name="Race")
        for key, circuit in zip(sessions["session_key"], sessions["circuit_short_name"]):
            names[key] = circuit
    rows = []
    for (year, name), own in mine.groupby(["Year", "Race"]):
        if (year, name) not in races:
            continue
        race = races[year, name]
        codes = get("drivers", session_key=race["key"]).set_index("driver_number")["name_acronym"]
        order = own[own["Share"] == 0]["Driver"].tolist()  # grid order, the same as the cars in races.json
        code = dict(zip(order, (codes.get(car[0]) for car in race["cars"])))
        rows.append(own.assign(Circuit=names[race["key"]], Code=own["Driver"].map(code)))
    both = pd.concat(rows).merge(room, left_on=["Year", "Circuit", "Share", "Code"], right_on=["Year", "Circuit", "Through", "Driver"], suffixes=("", "Room"))
    both = both[~both["Out"]]
    actual = both["ActualRoom"]
    both = both.assign(ModelMean=(both["Forecast"] - actual).abs(), ModelMiddle=(both["Middle"] - actual).abs(),
                       Room=(both["ForecastRoom"] - actual).abs(), Order=(both["NowRoom"] - actual).abs())
    table = pd.concat([both.groupby("Share")[COLUMNS].mean(), both[COLUMNS].mean().to_frame("All").T])
    print(len(both), "forecasts in", both["RaceId"].nunique(), "races")
    print(table.round(2))
    for name in ("ModelMiddle", "ModelMean"):
        gaps = both.groupby("RaceId").apply(lambda r: (r["Room"] - r[name]).mean(), include_groups=False)
        dice = np.random.default_rng(0)
        draws = [gaps.sample(len(gaps), replace=True, random_state=dice).mean() for _ in range(2000)]
        print(name, "ahead by", round(gaps.mean(), 2), "places, 95% interval", np.quantile(draws, [0.025, 0.975]).round(2), "better in", int((gaps > 0).sum()))
    table.round(3).to_csv(HERE / "results" / "against-control-room.csv")

    # The same for one stop: where the pit wall page said it would put the car, on the stops that both were asked about.
    mine = pd.read_csv(HERE / "results" / "stops.csv")
    wall = pd.read_csv(HERE.parent / "23-control-room" / "pit-wall" / "results" / "stops.csv")
    who = pd.concat(rows).drop_duplicates(["Year", "Race", "Driver"])[["Year", "Race", "Driver", "Circuit", "Code"]]
    both = mine.merge(who, on=["Year", "Race", "Driver"]).merge(wall[wall["Track"] == "Green"], left_on=["Year", "Circuit", "Code", "Lap"],
                                                                 right_on=["Year", "Circuit", "Driver", "Lap"], suffixes=("", "Wall"))
    print(len(both), "stops. Model", round((both["Forecast"] - both["Actual"]).abs().mean(), 2), "pit wall", round((both["ForecastWall"] - both["ActualWall"]).abs().mean(), 2),
          "usual drop", round((both["Before"] + (both["Actual"] - both["Before"]).median() - both["Actual"]).abs().mean(), 2), "same place recorded", round((both["Actual"] == both["ActualWall"]).mean(), 2))


if __name__ == "__main__":
    main()
