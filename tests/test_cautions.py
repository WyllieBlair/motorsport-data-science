"""Checks on simulated seasons, where the true rates are known."""

import numpy as np
import pandas as pd
import pytest

from racelab.cautions import KINDS, deployments, fit, validate


def season(circuit_rates, years=4, first_lap=0.15, laps=60, seed=0):
    rng = np.random.default_rng(seed)
    races, events = [], []
    for year in range(years):
        for circuit, rate in circuit_rates.items():
            race = len(races)
            races.append({"Race": race, "Year": year, "Circuit": circuit, "Laps": laps})
            chance = np.full(laps, rate)
            chance[0] = first_lap
            events += [{"Race": race, "Lap": lap + 1} for lap in np.flatnonzero(rng.random(laps) < chance)]
    return pd.DataFrame(races), pd.DataFrame(events)


def test_reads_every_wording():
    messages = pd.DataFrame({
        "lap_number": [None, 12, 14, 30, 33],
        "message": ["SAFETY CAR DEPLOYED", "VIRTUAL SAFETY CAR DEPLOYED", "SAFETY CAR IN THIS LAP",
                    "VSC DEPLOYED", "CAR 4 NOTED - SAFETY CAR INFRINGEMENT"]})
    found = deployments(messages)
    assert found["Lap"].tolist() == [1, 12, 30]
    assert found["Kind"].tolist() == [KINDS[0], KINDS[1], KINDS[1]]


def test_recovers_the_true_rates():
    races, events = season({f"C{n}": 0.01 for n in range(20)}, years=50)
    model = fit(races, events)
    assert model.first_lap == pytest.approx(0.15, abs=0.03)
    assert model.rate == pytest.approx(0.01, rel=0.1)
    had = races["Race"].isin(events["Race"]).mean()
    assert model.in_race("C0", 60) == pytest.approx(had, abs=0.05)


def test_circuits_are_separated_only_when_they_differ():
    alike = fit(*season({f"C{n}": 0.01 for n in range(20)}, years=10))
    differ = fit(*season({f"C{n}": 0.002 if n % 2 else 0.04 for n in range(20)}, years=10))
    assert differ.strength < alike.strength
    assert differ.per_lap("C0") > 5 * differ.per_lap("C1")
    low, high = differ.interval("C0", 60)
    assert low < 1 - 0.85 * np.exp(-0.04 * 59) < high


def test_a_new_circuit_gets_the_average_rate():
    model = fit(*season({"A": 0.01, "B": 0.02}, years=10))
    assert model.per_lap("New") == pytest.approx(model.rate)


def test_validation_never_uses_the_season_it_predicts():
    races, events = season({"A": 0.01, "B": 0.02}, years=4)
    before = validate(races, events)
    changed = events[~events["Race"].isin(races.loc[races["Year"] == 3, "Race"])]
    after = validate(races, changed)
    last = before["Year"] == 3
    pd.testing.assert_series_equal(before.loc[last, "Model"], after.loc[last, "Model"])
