"""Checks on made-up teammates whose habits are known."""

import numpy as np
import pandas as pd
import pytest

from racelab import habits

ZONES = ["Slow", "Fast"]


def season(habit: float, weekend: float, once: float, pairs: int = 60) -> pd.DataFrame:
    """Gains in two zones, built from three known sources of difference."""
    rng, rows = np.random.default_rng(1), []
    for pair in range(pairs):
        always = habit * (-1) ** pair
        for circuit in "abcdefghijkl":
            here = always + weekend * rng.normal()
            for _ in range(3):
                extra, gap = here + once * rng.normal(), rng.normal(0, 0.3)
                gains = np.array([0.6 * gap + extra, 0.4 * gap - extra])
                names = [f"A{pair}", f"B{pair}"]
                sign = 1 if gap >= 0 else -1
                rows.append({"Year": 2024, "Circuit": circuit, "Faster": names[::sign][0], "Slower": names[::sign][1],
                             **{f"Gain {z}": sign * g for z, g in zip(ZONES, gains)}})
    return pd.DataFrame(rows)


def test_known_sources_are_told_apart():
    table = habits.sources(habits.profiles(season(0.1, 0.05, 0.1), ZONES), ZONES)
    truth = np.array([0.1**2, 0.05**2, 0.1**2]) / (2 * 0.1**2 + 0.05**2)
    assert table["Share"].to_numpy() == pytest.approx(truth, abs=0.05)
    assert ((table["Low"] < truth) & (truth < table["High"])).all()


def test_mistakes_alone_are_not_called_habits():
    profile = habits.profiles(season(0.0, 0.0, 0.1), ZONES)
    assert abs(habits.sources(profile, ZONES)["Share"][0]) < 0.03
    assert habits.strengths(profile, ZONES)["Holds"].sum() == 0


def test_a_strong_habit_is_found_and_credited_to_the_right_driver():
    table = season(0.0, 0.02, 0.05, pairs=10)
    extra = np.where(table["Faster"] == "A3", 0.2, np.where(table["Slower"] == "A3", -0.2, 0))
    table["Gain Slow"] += extra
    table["Gain Fast"] -= extra
    found = habits.strengths(habits.profiles(table, ZONES), ZONES).query("Holds")
    assert set(zip(found["Driver"], found["Zone"])) == {("A3", "Slow"), ("B3", "Fast")}
    assert found["Gain"].to_numpy() == pytest.approx(0.2, abs=0.03)
