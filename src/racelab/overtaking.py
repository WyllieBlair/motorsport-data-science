"""How much quicker a car must be to overtake at each circuit.

Looks at pairs of cars running nose to tail under green. If the one behind has
the pace to catch the one ahead within the lap, did it get past? The answer is
modelled as a logistic curve in its pace advantage, with a midpoint for each
circuit pulled towards the average of all circuits.
"""

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from racelab.strategy import FOLLOW

CIRCUIT_SD = 0.25  # how far circuits are expected to differ, in seconds


def chances(raw: pd.DataFrame, speed: pd.Series) -> pd.DataFrame:
    """Every chance to overtake in one race.

    `speed` is each lap's expected time from tyres and driver, aligned with
    `raw`. Lower is quicker, and only differences matter.
    """
    laps = raw.assign(Speed=speed).sort_values(["LapNumber", "Time"])
    following = laps[["Driver", "LapNumber", "Time", "Speed", "PitIn", "PitOut", "Green"]].copy()
    following["LapNumber"] -= 1
    laps = laps[["Driver", "LapNumber", "Time"]].merge(
        following, on=["Driver", "LapNumber"], suffixes=("", "Next"), how="left")
    laps = laps.dropna(subset=["Time"]).sort_values(["LapNumber", "Time"])
    laps["Clear"] = laps["Green"].eq(True) & laps["PitIn"].eq(False) & laps["PitOut"].eq(False)
    ahead = laps.groupby("LapNumber")[["Time", "TimeNext", "Speed", "Clear"]].shift(1)

    table = pd.DataFrame({
        "Gap": laps["Time"] - ahead["Time"],
        "Advantage": ahead["Speed"] - laps["Speed"],
        "Passed": laps["TimeNext"] < ahead["TimeNext"],
    })
    usable = (laps["Clear"] & ahead["Clear"].eq(True) & laps["TimeNext"].notna()
              & ahead["TimeNext"].notna() & (laps["LapNumber"] > 1))
    table = table[usable].dropna()
    return table[table["Gap"] - table["Advantage"] < FOLLOW].reset_index(drop=True)


def fit_difficulty(table: pd.DataFrame) -> tuple[pd.Series, float]:
    """Pace advantage giving a 50% chance of passing per circuit, and the curve's spread."""
    circuit = table["Circuit"].astype("category")
    codes, passed = circuit.cat.codes.to_numpy(), table["Passed"].to_numpy(bool)
    advantage = table["Advantage"].to_numpy()

    def loss(params):
        mean, log_spread, shift = params[0], params[1], params[2:]
        z = (advantage - mean - shift[codes]) / np.exp(log_spread)
        return np.logaddexp(0, np.where(passed, -z, z)).sum() + (shift**2).sum() / (2 * CIRCUIT_SD**2)

    names = circuit.cat.categories
    best = minimize(loss, np.r_[1.0, -0.7, np.zeros(len(names))]).x
    return pd.Series(best[0] + best[2:], index=names), float(np.exp(best[1]))
