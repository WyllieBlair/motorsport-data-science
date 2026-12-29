"""Checks on simulated seasons, where each driver's and car's pace is known."""

import sqlite3

import numpy as np
import pandas as pd
import pytest

from racelab.drivers import (against_group, car_share, fit, qualifying_gaps, race_pace, race_places, share_ranges,
                             teammate_gaps, validate)
from racelab.results_db import SCHEMA

TRUE = {"Car": 0.8, "Weekend": 0.3, "Driver": 0.3, "Form": 0.1, "Noise": 0.2}


@pytest.fixture(scope="module")
def simulated():
    rng = np.random.default_rng(4)
    drivers = [f"d{n:02}" for n in range(30)]
    skill = dict(zip(drivers, rng.normal(0, TRUE["Driver"], len(drivers))))
    rows, race = [], 0
    for year in range(12):
        seats = rng.permutation(drivers)[:20].reshape(10, 2)
        cars = rng.normal(0, TRUE["Car"], 10)
        form = rng.normal(0, TRUE["Form"], (10, 2))
        for _ in range(15):
            race += 1
            for team in range(10):
                weekend = rng.normal(0, TRUE["Weekend"])
                for seat in range(2):
                    driver = seats[team, seat]
                    gap = 2 + cars[team] + form[team, seat] + weekend + skill[driver] + rng.normal(0, TRUE["Noise"])
                    rows.append({"Race": race, "Year": year, "Team": f"t{team}", "Driver": driver,
                                 "Name": driver, "Gap": gap})
    return pd.DataFrame(rows), skill


def test_recovers_the_spreads(simulated):
    spread = fit(simulated[0]).spread
    for part, true in TRUE.items():
        assert spread[part] == pytest.approx(true, rel=0.35), part
    assert car_share(spread) == pytest.approx(car_share(TRUE), abs=0.08)


def test_recovers_each_driver_within_the_stated_error(simulated):
    gaps, skill = simulated
    drivers = sorted(gaps["Driver"].unique())
    table = against_group(fit(gaps), drivers)
    truth = np.array([skill[d] for d in drivers])
    off = (table["Gap"] - (truth - truth.mean())) / table["Error"]
    assert (off.abs() < 1.96).mean() > 0.85
    assert np.corrcoef(table["Gap"], truth)[0, 1] > 0.9


def test_predictions_beat_equal_teammates(simulated):
    gaps, _ = simulated
    points = gaps[["Year", "Driver"]].drop_duplicates().assign(Points=1.0)
    tested = validate(gaps, points, first_test=8)
    assert len(tested) > 10
    assert (tested["Actual"] - tested["Predicted"]).abs().mean() < tested["Actual"].abs().mean()


def test_teammate_gap_has_the_right_sign():
    gaps = pd.DataFrame([{"Race": r, "Year": 1, "Team": "t", "Driver": d, "Gap": g}
                         for r in range(6) for d, g in (("a", 0.5), ("b", 0.2))])
    pair = teammate_gaps(gaps).iloc[0]
    assert (pair["A"], pair["B"]) == ("a", "b") and pair["Gap"] == pytest.approx(0.3)


def test_teammates_are_compared_in_the_last_segment_they_share():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA.read_text(encoding="utf-8"))
    db.execute("INSERT INTO races VALUES (1, 2020, 1, 'Race', '2020-01-01', 'x')")
    db.executemany("INSERT INTO drivers VALUES (?, ?, NULL)", [(d, d) for d in "abcd"])
    db.executemany("INSERT INTO qualifying VALUES (1, ?, ?, ?, ?, ?, ?)", [
        ("a", "one", 1, 100.0, 98.0, 97.0), ("b", "one", 2, 101.0, 99.0, None),
        ("c", "two", 3, 102.0, None, None), ("d", "two", 4, 110.0, None, None),
    ])
    gaps = qualifying_gaps(db, 2020, 2020).set_index("Driver")["Gap"]
    assert gaps["a"] == pytest.approx(0) and gaps["b"] == pytest.approx(100 / 98)
    assert "c" not in gaps and "d" not in gaps  # d never set a real time


def test_race_places_need_both_teammates_classified():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA.read_text(encoding="utf-8"))
    db.execute("INSERT INTO races VALUES (1, 2020, 1, 'Race', '2020-01-01', 'x')")
    db.executemany("INSERT INTO drivers VALUES (?, ?, NULL)", [(d, d) for d in "abcd"])
    db.executemany("INSERT INTO results VALUES (NULL, 1, 'race', ?, ?, '1', 1, ?, ?, 0, 50, 'Finished')",
                   [("a", "one", 1, 1), ("b", "one", 3, 1), ("c", "two", 2, 1), ("d", "two", 4, 0)])
    assert race_places(db, 2020, 2020).set_index("Driver")["Gap"].to_dict() == {"a": 1.0, "b": 3.0}


def test_stated_range_covers_the_true_share(simulated):
    low, high = share_ranges(fit(simulated[0], doubt=True), car_share)
    assert low < car_share(TRUE) < high
    assert high - low < 0.3


def test_follows_a_driver_who_improves():
    rng = np.random.default_rng(1)
    rows, race = [], 0
    for year in range(10):
        for _ in range(15):
            race += 1
            for team in range(8):
                car = 0.1 * team
                for seat in range(2):
                    # The first driver gains 0.1% on everyone else each season.
                    level = -0.1 * year if (team, seat) == (0, 0) else 0
                    rows.append({"Race": race, "Year": year, "Team": f"t{team}", "Driver": f"d{team}{seat}",
                                 "Name": "", "Gap": 2 + car + level + rng.normal(0, 0.1)})
    found = fit(pd.DataFrame(rows), steps=True)
    assert found.spread["Step"] > 0.01
    assert found.compare("d00", "d01")[0] == pytest.approx(-0.9, abs=0.15)
    assert found.loss < fit(pd.DataFrame(rows)).loss - 10


def test_race_pace_ignores_stops_and_safety_cars():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA.read_text(encoding="utf-8"))
    db.execute("INSERT INTO races VALUES (1, 2020, 1, 'Race', '2020-01-01', 'x')")
    base = {"a": 99.0, "b": 100.0, "c": 100.0, "d": 100.0, "e": 101.0, "f": 101.0}
    db.executemany("INSERT INTO drivers VALUES (?, ?, NULL)", [(d, d) for d in base])
    db.executemany("INSERT INTO results VALUES (NULL, 1, 'race', ?, ?, '1', 1, 1, 1, 0, 40, 'Finished')",
                   [(d, "one" if d in "ab" else "two" if d in "cd" else "three") for d in base])
    for driver, pace in base.items():
        for lap in range(1, 11 if driver == "f" else 41):  # f retires early, so e has no teammate
            seconds = pace * (1.5 if 20 <= lap <= 25 else 1) + (22 if lap == 15 and driver == "a" else 0)
            db.execute("INSERT INTO lap_times VALUES (1, ?, ?, NULL, ?)", (driver, lap, seconds))
    gaps = race_pace(db, 2020, 2020).set_index("Driver")["Gap"]
    assert gaps.to_dict() == pytest.approx({"a": -1, "b": 0, "c": 0, "d": 0})
