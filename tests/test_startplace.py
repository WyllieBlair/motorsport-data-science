"""Checks on simulated races, where the pull of the starting place is known."""

import numpy as np
import pandas as pd
import pytest

from racelab.startplace import bootstrap, fit_power, leave_one_out, podium_loss, win_chance


def simulate(power: float, count: int, seed: int = 2) -> list[pd.DataFrame]:
    rng, races = np.random.default_rng(seed), []
    for year in range(count):
        grid = np.arange(1, 27)
        chance = win_chance(26, power)
        order = rng.choice(26, 26, replace=False, p=chance)
        place = np.empty(26)
        place[order] = np.arange(1, 27)
        races.append(pd.DataFrame({"Year": year, "Grid": grid, "Place": np.where(place > 20, np.nan, place)}))
    return races


@pytest.mark.parametrize("power", [0.0, 1.0])
def test_recovers_the_power(power):
    assert fit_power(simulate(power, 300)) == pytest.approx(power, abs=0.12)


def test_bootstrap_range_holds_the_truth():
    low, high = np.quantile(bootstrap(simulate(1.0, 28), 500, np.random.default_rng(0)), [0.025, 0.975])
    assert low < 1.0 < high


def test_loss_of_the_winner_is_the_chance_it_was_given():
    race = pd.DataFrame({"Year": 1, "Grid": [1, 2], "Place": [2, 1]})
    assert podium_loss(race, 1.0, 1) == pytest.approx(-np.log(1 / 3))


def test_the_grid_helps_only_when_it_matters():
    useful, useless = leave_one_out(simulate(1.0, 20)), leave_one_out(simulate(0.0, 20))
    assert useful["Model"].mean() < useful["Equal"].mean() - 0.3
    assert useless["Model"].mean() == pytest.approx(useless["Equal"].mean(), abs=0.12)
