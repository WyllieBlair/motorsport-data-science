"""Checks on simulated seasons, where the true rates are known."""

import sqlite3

import numpy as np
import pandas as pd
import pytest

from racelab import cautions
from racelab.cautions import KINDS, after_caution, deployments, fit, history, lap_table, restart_table, validate
from racelab.results_db import SCHEMA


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


def test_laps_soon_after_a_caution_are_counted():
    races = pd.DataFrame([{"Race": 1, "Year": 1, "Circuit": "A", "Laps": 20}])
    events = pd.DataFrame({"Race": [1, 1], "Lap": [4, 7]})
    laps = lap_table(races, events, events)
    assert laps.loc[laps["Recent"], "Lap"].tolist() == [5, 6, 7, 8, 9, 10, 11, 12]
    assert after_caution(laps)["Recent"] == pytest.approx(1 / 8)


def test_no_clustering_is_found_when_there_is_none():
    races, events = season({f"C{n}": 0.02 for n in range(20)}, years=20)
    found = after_caution(lap_table(races, events, events))
    assert found["Low"] < 1 < found["High"]


def test_forward_validation_uses_only_earlier_seasons():
    races, events = season({"A": 0.01, "B": 0.02}, years=5)
    before = validate(races, events, first_test=3)
    changed = events[~events["Race"].isin(races.loc[races["Year"] >= 3, "Race"])]
    after = validate(races, changed, first_test=3)
    assert set(before["Year"]) == {3, 4}
    pd.testing.assert_series_equal(before["Model"][:2], after["Model"][:2])


def test_laps_behind_the_safety_car_are_left_out():
    races = pd.DataFrame([{"Race": 1, "Year": 1, "Circuit": "A", "Laps": 20}])
    laps = restart_table(races, pd.DataFrame({"Race": [1, 1], "Lap": [4, 11], "End": [8, 21]}))
    assert laps["Lap"].tolist() == [2, 3, 4, 8, 9, 10, 11]
    assert laps.loc[laps["Recent"], "Lap"].tolist() == [8, 9, 10, 11]
    assert laps.loc[laps["Hit"], "Lap"].tolist() == [4, 11]


def test_reads_the_long_record(tmp_path, monkeypatch):
    path = tmp_path / "record.csv"
    path.write_text("Race,Cause,Deployed,Retreated,FullLaps\n2020 Test GP,Accident,1,4.0,2\n"
                    "2020 Wet GP,Rain,1,6,5\n2020 Wet GP,Stranded car,48,,2\n2009 Old GP,Accident,3,5,1\n")
    monkeypatch.setattr(cautions, "RECORD", path)
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA.read_text(encoding="utf-8"))
    db.execute("INSERT INTO circuits VALUES ('x', 'X', 'X', 'X')")
    db.executemany("INSERT INTO races VALUES (?, 2020, ?, ?, '2020-01-01', 'x')", [(1, 1, "Test GP"), (2, 2, "Wet GP")])
    db.executemany("INSERT INTO results VALUES (NULL, ?, 'race', 'd', 't', '1', 1, 1, 1, 25, 50, 'Finished')",
                   [(1,), (2,)])
    races, events = history(db, 2010, 2026)
    assert races["Laps"].tolist() == [50, 50]
    # The wet start behind the safety car is not a deployment, and the last one never ended.
    assert events.to_numpy().tolist() == [[1, 1, 4], [2, 48, 51]]
