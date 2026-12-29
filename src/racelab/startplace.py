"""How much the starting place decides a race, from finishing orders alone.

The winner is drawn from the starters with chances proportional to 1 / grid ** power.
Second place is drawn the same way from the cars left, and so on (a Plackett-Luce
model). A power of 0 means the grid does not matter.
"""

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

PLACES = 3  # fit to the podium: lower places say more about survival than speed


def strengths(grid: np.ndarray, power: float) -> np.ndarray:
    return np.asarray(grid, float) ** -power


def podium_loss(race: pd.DataFrame, power: float, places: int = PLACES) -> float:
    """Minus the log of the chance the model gave to what happened."""
    left, loss = race, 0.0
    for place in range(1, places + 1):
        chance = strengths(left["Grid"], power)
        got = (left["Place"] == place).to_numpy()
        if not got.any():
            continue
        loss -= np.log(chance[got][0] / chance.sum())
        left = left[~got]
    return loss


def fit_power(races: list[pd.DataFrame]) -> float:
    return float(minimize_scalar(lambda p: sum(podium_loss(r, p) for r in races), bounds=(-1, 4), method="bounded").x)


def bootstrap(races: list[pd.DataFrame], draws: int, rng: np.random.Generator) -> np.ndarray:
    """The power refitted to whole races drawn at random with replacement."""
    powers = np.linspace(-1, 4, 501)
    loss = np.array([[podium_loss(r, p) for p in powers] for r in races])
    picks = rng.integers(0, len(races), (draws, len(races)))
    return powers[loss[picks].sum(axis=1).argmin(axis=1)]


def win_chance(field: int, power: float) -> np.ndarray:
    """Chance of winning from each grid place in a field of this size."""
    chance = strengths(np.arange(1, field + 1), power)
    return chance / chance.sum()


def leave_one_out(races: list[pd.DataFrame]) -> pd.DataFrame:
    """For each race, the winner's loss when the model is fitted to all the others, and with equal chances."""
    rows = []
    for i, race in enumerate(races):
        power = fit_power(races[:i] + races[i + 1:])
        rows.append({"Year": race["Year"].iloc[0], "Model": podium_loss(race, power, 1), "Equal": np.log(len(race))})
    return pd.DataFrame(rows)
