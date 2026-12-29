import numpy as np
import pandas as pd
import pytest

from racelab.form import FormModel, fit_form, form, predict


def season(rng, races=12, drivers=20, year=2024):
    true = rng.normal(0, 0.006, drivers)
    return pd.concat([pd.DataFrame({
        "Year": year, "Round": r, "Driver": [f"D{d}" for d in range(drivers)],
        "QualiPace": true + rng.normal(0, 0.004, drivers),
        "RacePace": true + rng.normal(0, 0.002, drivers)}) for r in range(1, races + 1)], ignore_index=True)


def test_form_uses_only_earlier_races_of_the_season():
    table = pd.DataFrame({"Year": [2024, 2024, 2024, 2025], "Round": [1, 2, 3, 1], "Driver": "A",
                          "RacePace": [0.010, np.nan, 0.030, 0.050]})
    result = form(table, half_life=100)
    assert result["Seen"].iloc[[0, 3]].tolist() == [0, 0]
    assert result["Form"].iloc[2] == pytest.approx(0.010)  # the unmeasured race is skipped
    later = table.assign(RacePace=[0.010, np.nan, 9.0, 0.050])
    assert form(later, 100).iloc[:3].equals(result.iloc[:3])


def test_form_helps_when_qualifying_is_noisy():
    rng = np.random.default_rng(0)
    model, quali = fit_form(season(rng)), fit_form(season(rng), use_form=False)
    unseen = season(rng, year=2025)
    def error(m):
        return (predict(unseen, m) - unseen["RacePace"]).abs().mean()
    assert error(model) < 0.8 * error(quali)


def test_a_driver_without_a_qualifying_lap_gets_their_form():
    table = pd.DataFrame({"Year": 2024, "Round": [1, 1, 2, 2], "Driver": list("ABAB"),
                          "QualiPace": [0.0, 0.01, 0.0, np.nan], "RacePace": [-0.005, 0.005, np.nan, np.nan]})
    guess = predict(table, FormModel(1.0, 0.8, 100, 0.5))
    assert guess.notna().all() and guess.iloc[3] > guess.iloc[2]
