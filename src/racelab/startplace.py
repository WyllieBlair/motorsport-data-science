"""How much the starting place decides a race, from finishing orders alone.

The winner is drawn from the starters with chances proportional to 1 / grid ** power.
Second place is drawn the same way from the cars left, and so on (a Plackett-Luce
model). A power of 0 means the grid does not matter.

The chances can also fall by exp(-pace * gap), where gap is the qualifying time in
percent off the fastest. With both in the model, the power says what the starting
place is worth between two cars that were equally quick in qualifying.
"""

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

PLACES = 3  # fit to the podium: lower places say more about survival than speed


SLOWEST = 3.0  # percent off the pace: crashes, rain and cars with no time all count as this


def add_gap(race: pd.DataFrame) -> pd.DataFrame:
    """Add each car's qualifying gap, in percent off the fastest."""
    gap = 100 * (race["Qualifying"] / race["Qualifying"].min() - 1)
    return race.assign(Gap=gap.fillna(SLOWEST).clip(upper=SLOWEST))


def strengths(grid: np.ndarray, power: float) -> np.ndarray:
    return np.asarray(grid, float) ** -power


def podium_loss(race: pd.DataFrame, power: float, places: int = PLACES, pace: float = 0.0) -> float:
    """Minus the log of the chance the model gave to what happened."""
    chance, finished = strengths(race["Grid"], power), race["Place"].to_numpy()
    if pace:
        chance = chance * np.exp(-pace * race["Gap"].to_numpy())
    left, loss = chance.sum(), 0.0
    for place in range(1, places + 1):
        got = finished == place
        if got.any():
            loss -= np.log(chance[got][0] / left)
            left -= chance[got][0]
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


POWERS, PACES = np.linspace(-1, 2, 61), np.linspace(0, 4, 81)


def loss_surface(races: list[pd.DataFrame], places: int = PLACES) -> np.ndarray:
    """The loss of every race at every pair of POWERS and PACES."""
    return np.array([[[podium_loss(r, p, places, q) for q in PACES] for p in POWERS] for r in races])


def _best(total: np.ndarray, use_grid: bool, use_pace: bool) -> tuple[int, int]:
    rows = range(len(POWERS)) if use_grid else [int(np.abs(POWERS).argmin())]
    part = total[rows, :] if use_pace else total[rows, :1]
    row, column = np.unravel_index(part.argmin(), part.shape)
    return rows[row], int(column)


def compare(races: list[pd.DataFrame]) -> pd.DataFrame:
    """Each race's winner predicted from the other races, by grid, by qualifying time, and by both."""
    podium, winner = loss_surface(races), loss_surface(races, 1)
    rows = []
    for i, race in enumerate(races):
        others = podium.sum(axis=0) - podium[i]
        rows.append({"Year": race["Year"].iloc[0], "Equal": np.log(len(race)),
                     "Grid": winner[i][_best(others, True, False)], "Pace": winner[i][_best(others, False, True)],
                     "Both": winner[i][_best(others, True, True)]})
    return pd.DataFrame(rows)


def fit_both(races: list[pd.DataFrame], draws: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """The power and pace fitted together, and refitted to whole races drawn at random with replacement."""
    surface = loss_surface(races)
    pick = lambda total: np.array([POWERS[(b := _best(total, True, True))[0]], PACES[b[1]]])  # noqa: E731
    draws = [pick(surface[rng.integers(0, len(races), len(races))].sum(axis=0)) for _ in range(draws)]
    return pick(surface.sum(axis=0)), np.array(draws)
