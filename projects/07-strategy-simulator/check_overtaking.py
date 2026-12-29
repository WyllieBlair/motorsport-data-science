"""Compare on-track passes per race in the simulator with the real 2025 races.

This was run after the 2025 backtest, to find out why measured overtaking made
the predicted order worse. Writes results/passes-2025.csv.
"""

from pathlib import Path

import pandas as pd
from prerace import circuit_facts, race_model, season_facts
from run import CIRCUITS, rival_plans

from racelab import openf1
from racelab.strategy import simulate

SINGLE = 1.7  # seconds, the single value used in the 2025 backtest
RUNS = 200


def real_passes(year: int, circuit: str) -> int:
    """Neighbours on the road who swapped places over a green lap with no stops."""
    laps = openf1.race_laps(year, circuit)
    laps["Clear"] = laps["Green"] & ~laps["PitIn"] & ~laps["PitOut"]
    following = laps[["Driver", "LapNumber", "Time", "Clear"]].assign(LapNumber=laps["LapNumber"] - 1)
    laps = laps.dropna(subset=["Time"]).merge(following, on=["Driver", "LapNumber"], how="left", suffixes=("", "Next"))
    laps = laps[laps["LapNumber"] > 1].sort_values(["LapNumber", "Time"])
    ahead = laps.groupby("LapNumber")[["TimeNext", "ClearNext"]].shift(1)
    both = laps["ClearNext"].eq(True) & ahead["ClearNext"].eq(True)
    return int((both & (laps["TimeNext"] < ahead["TimeNext"])).sum())


def main() -> None:
    past = [2023, 2024]
    facts = {c: circuit_facts(past, c) for c in CIRCUITS}
    season = season_facts(past, facts)
    rows = []
    for circuit in CIRCUITS:
        row = {"Circuit": circuit, "Real": real_passes(2025, circuit)}
        for name, value in {"One value": SINGLE, "Measured": None}.items():
            model = race_model(2025, circuit, facts[circuit], season, value, drop=False)
            passes: list[float] = []
            simulate(model, rival_plans(model), RUNS, passes=passes)
            row[name] = sum(passes)
        rows.append(row)
    table = pd.DataFrame(rows).set_index("Circuit")
    table.loc["All races"] = table.mean()
    table.round(1).to_csv(Path(__file__).parent / "results" / "passes-2025.csv")
    print(table.round(1).to_string())


if __name__ == "__main__":
    main()
