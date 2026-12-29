import numpy as np
import pandas as pd
import pytest

from racelab.overtaking import chances, fit_difficulty


def test_known_difficulty_is_recovered():
    rng = np.random.default_rng(0)
    true = {"Easy": 0.7, "Middle": 1.0, "Hard": 1.3}
    circuit = np.repeat(list(true), 3000)
    advantage = rng.uniform(-0.5, 2.5, len(circuit))
    chance = 1 / (1 + np.exp(-(advantage - pd.Series(circuit).map(true)) / 0.4))
    table = pd.DataFrame({"Circuit": circuit, "Advantage": advantage, "Passed": rng.random(len(circuit)) < chance})
    middle, spread = fit_difficulty(table)
    assert middle.to_dict() == pytest.approx(true, abs=0.08)
    assert spread == pytest.approx(0.4, abs=0.05)


def test_chances_need_a_car_within_reach():
    laps = pd.DataFrame({
        "Driver": list("ABC") * 3, "LapNumber": np.repeat([1, 2, 3], 3),
        # On lap 2, B is 0.5 s behind A and passes. C is 10 s back.
        "Time": [90, 91, 95, 180, 180.5, 190.5, 270.4, 270, 281],
        "PitIn": False, "PitOut": False, "Green": True,
    })
    table = chances(laps, laps["Driver"].map({"A": 0.6, "B": 0.0, "C": 0.0}))
    assert len(table) == 1
    assert table["Passed"].item() and table["Advantage"].item() == pytest.approx(0.6)
    laps.loc[laps["LapNumber"] == 3, "Green"] = False
    assert chances(laps, laps["Driver"].map({"A": 0.6, "B": 0.0, "C": 0.0})).empty
