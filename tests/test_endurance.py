"""Checks on small races, where the best plan can be worked out another way."""

from dataclasses import replace
from itertools import product

import numpy as np
import pytest

from racelab.endurance import (CLOSED, GREEN, OPEN, STAY, TYRES, Race, draw_cautions, fixed_rule,
                               longest_drive, optimal, simulate, solve)

RACE = Race(laps=60, stint_laps=10, tyre_sets=5, max_tyre_age=30, caution_rate=0.03, caution_laps=5,
            refuel=40, tyre_change=20, pit_lane=30, caution_stop=10, closed_penalty=30, wear=0.1)


def test_matches_trying_every_plan_when_there_are_no_cautions():
    race = replace(RACE, laps=12, stint_laps=5, tyre_sets=2, caution_rate=0.0)
    track = np.zeros((1, race.laps), dtype=np.int8)
    best = np.inf
    for plan in product(range(3), repeat=race.laps):
        if 1 <= sum(a != STAY for a in plan) <= 3 and plan.count(TYRES) <= 1:
            try:
                run = simulate(race, track, lambda left, *_: np.array([plan[race.laps - left]]))
            except ValueError:
                continue
            best = min(best, run["loss"][0])
    assert solve(race)[0] == pytest.approx(best, abs=1e-3)


def test_expected_loss_matches_simulated_races():
    expected, policy = solve(RACE)
    loss = simulate(RACE, draw_cautions(RACE, 20_000), optimal(policy))["loss"]
    assert loss.mean() == pytest.approx(expected, abs=4 * loss.std() / np.sqrt(len(loss)))


def test_best_policy_beats_simple_rules():
    _, policy = solve(RACE)
    track = draw_cautions(RACE, 5_000)
    best = simulate(RACE, track, optimal(policy))["loss"].mean()
    for share in (0.0, 0.5, 2.0):
        assert best < simulate(RACE, track, fixed_rule(RACE, share))["loss"].mean()


def test_cautions_have_the_requested_rate_and_length():
    race = replace(RACE, laps=2_000)
    track = draw_cautions(race, 200)
    starts = (track == CLOSED).sum()
    assert starts / (track == GREEN).sum() == pytest.approx(race.caution_rate, rel=0.05)
    assert (track != GREEN).sum() / starts == pytest.approx(race.caution_laps, rel=0.05)
    assert (track[:, 1:][track[:, :-1] == CLOSED] == OPEN).all()


def test_longest_drive_counts_hours_inside_the_window():
    # One-hour laps, a stop every lap, two stints each for two drivers.
    stops = np.ones((1, 12), dtype=bool)
    stops[0, 0] = False
    hours = np.full((1, 12), 3600.0)
    assert longest_drive(stops, hours, stints=2, drivers=2)[0] == pytest.approx(4)
    assert longest_drive(stops, hours, stints=6, drivers=2)[0] == pytest.approx(6)
