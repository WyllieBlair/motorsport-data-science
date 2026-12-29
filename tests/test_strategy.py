"""Checks on cases where the right answer is known."""

from dataclasses import replace

import numpy as np
import pytest

from racelab.strategy import RaceModel, Strategy, candidates, clean_air_time, simulate


@pytest.fixture
def model():
    return RaceModel(
        laps=50, drivers=tuple("ABCDEFGHIJ"), pace=np.arange(10) * 0.1, pace_sd=0.0, lap_sd=0.1,
        offset={"MEDIUM": 0.0, "HARD": 0.4}, wear={"MEDIUM": 0.08, "HARD": 0.04},
        max_stint={"MEDIUM": 35, "HARD": 45}, pit_loss=20.0, pit_sd=0.5,
        pass_advantage=0.8, safety_car_rate=0.0, retirement_rate=0.0,
    )


ONE_STOP = Strategy(("MEDIUM", "HARD"), (20,))


def test_every_run_is_a_full_finishing_order(model):
    model = replace(model, safety_car_rate=0.03, retirement_rate=0.003, pace_sd=0.2)
    result = simulate(model, candidates(model), 200)
    assert (np.sort(result, axis=1) == np.arange(1, 11)).all()


def test_same_seed_repeats(model):
    assert (simulate(model, [ONE_STOP], 50, seed=3) == simulate(model, [ONE_STOP], 50, seed=3)).all()


def test_grid_order_holds_when_cars_start_in_pace_order(model):
    average = simulate(model, [ONE_STOP], 300).mean(axis=0)
    assert np.abs(average - np.arange(1, 11)).max() < 1


def test_overtaking_difficulty_traps_a_quick_car(model):
    pace = model.pace.copy()
    pace[9] = -0.6  # the quickest car starts last
    easy = simulate(replace(model, pace=pace, pass_advantage=0.1), [ONE_STOP], 300)[:, 9].mean()
    hard = simulate(replace(model, pace=pace, pass_advantage=5.0), [ONE_STOP], 300)[:, 9].mean()
    assert easy < 2 and hard > easy + 3


def test_a_needless_stop_costs_places(model):
    extra = Strategy(("MEDIUM", "HARD", "HARD", "HARD"), (12, 24, 36))
    good = simulate(model, [ONE_STOP], 300, focus=("C", ONE_STOP))[:, 2].mean()
    bad = simulate(model, [ONE_STOP], 300, focus=("C", extra))[:, 2].mean()
    assert bad > good + 2


def test_retirements_match_the_rate(model):
    model = replace(model, retirement_rate=0.01, pace=np.array([-3.0] + [0.0] * 9))
    wins = (simulate(model, [ONE_STOP], 3000)[:, 0] == 1).mean()
    assert wins == pytest.approx(0.99**49, abs=0.05)


def test_candidates_are_legal_and_sorted(model):
    plans = candidates(model)
    assert plans
    for plan in plans:
        bounds = (0, *plan.stops, model.laps)
        assert len(set(plan.compounds)) >= 2
        for compound, a, b in zip(plan.compounds, bounds, bounds[1:]):
            assert b - a <= model.max_stint[compound]
    times = [clean_air_time(model, p) for p in plans]
    assert times == sorted(times)


def test_late_drop_adds_only_laps_past_the_onset(model):
    dropping = replace(model, drop_rate=0.1, drop_onset={"MEDIUM": 18.0})
    # Laps 19 and 20 on the medium lose an extra 0.1 and 0.2 s. The hard never drops.
    assert clean_air_time(dropping, ONE_STOP) - clean_air_time(model, ONE_STOP) == pytest.approx(0.3)


def test_late_drop_makes_long_stints_costly_in_the_race(model):
    dropping = replace(model, drop_rate=0.3, drop_onset={"MEDIUM": 12.0, "HARD": 15.0})
    two_stop = Strategy(("MEDIUM", "HARD", "HARD"), (16, 33))
    def gain(m):
        return (simulate(m, [ONE_STOP], 300, focus=("E", ONE_STOP))[:, 4].mean()
                - simulate(m, [ONE_STOP], 300, focus=("E", two_stop))[:, 4].mean())
    assert gain(dropping) > gain(model) + 1
