"""Checks on simulated championships, where each driver's level is known and drifts."""

import numpy as np
import pandas as pd
import pytest

from racelab.parity import fit
from racelab.ratings import rate, retirement_rates, teammate_gaps, validate, with_retirements

CARRY, YEARS = 0.9, 10


@pytest.fixture(scope="module")
def simulated():
    rng = np.random.default_rng(7)
    level, truth, rows = rng.normal(0, 0.5, 24), {}, []
    for year in range(YEARS):
        level = CARRY * level + rng.normal(0, 0.5 * np.sqrt(1 - CARRY**2), 24)
        truth[year] = level
        seats = rng.permutation(24)
        car = rng.normal(0, 0.3, 12)
        for rnd in range(12):
            rows += [{"Year": year, "Round": rnd, "Driver": f"d{d}", "Team": f"t{i // 2}", "Races": 2,
                      "Make": "Ford" if i // 2 % 2 else "GM", "Score": level[d] + car[i // 2] + rng.normal(0, 0.5)}
                     for i, d in enumerate(seats)]
    return pd.DataFrame(rows), truth


def test_recovers_levels_and_how_far_form_carries_over(simulated):
    scores, truth = simulated
    model = fit(scores, carry_over=True)
    # With 10 seasons a lasting level and slowly fading form look alike, so test their sum.
    assert model.spread["Carry"] > 0.5
    table = rate(model, [f"d{d}" for d in range(24)], YEARS - 1)
    known = truth[YEARS - 1] - truth[YEARS - 1].mean()
    assert np.corrcoef(table["Rating"], known)[0, 1] > 0.85
    assert ((table["Rating"] - known).abs() < 1.96 * table["Error"]).mean() > 0.8


def test_predictions_beat_equal_teammates(simulated):
    tested = validate(simulated[0], YEARS - 3)
    assert len(tested) > 20
    assert (tested["Actual"] - tested["Predicted"]).abs().mean() < 0.8 * tested["Actual"].abs().mean()


def test_teammate_gap_uses_only_shared_rounds():
    rows = [{"Year": 1, "Round": r, "Driver": d, "Team": "t", "Score": s}
            for r in range(6) for d, s in (("a", 0.5), ("b", 0.2))]
    rows += [{"Year": 1, "Round": 9, "Driver": "a", "Team": "t", "Score": 9.0}]
    pair = teammate_gaps(pd.DataFrame(rows)).iloc[0]
    assert pair["Gap"] == pytest.approx(0.3) and pair["Rounds"] == 6


def test_retirements_share_last_place_and_are_counted():
    starters = pd.DataFrame([{"Year": 1, "Round": r, "Race": r, "Driver": d, "Team": "t", "Make": "Ford", "Place": p}
                             for r in range(20) for d, p in (("a", 1.0), ("b", 2.0), ("c", None if r < 5 else 3.0))])
    assert (with_retirements(starters).query("Driver == 'c' and Race < 5")["Place"] > 2).all()
    rates = retirement_rates(starters).set_index("Driver")["Rate"]
    assert rates["c"] == pytest.approx(0.25) and rates["a"] == 0
