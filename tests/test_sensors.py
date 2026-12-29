"""Checks on a simulated car whose gear ratios are known."""

import numpy as np
import pandas as pd
import pytest

from racelab.sensors import (FAULTS, add_fault, alarm_level, alarms, calibrate, checks, combined, delays,
                             false_alarms, gear_ratios, monitored, unusual)

RATIOS = {3: 0.014, 4: 0.017, 5: 0.020, 6: 0.023, 7: 0.026, 8: 0.029}


def drive(seed, laps=60):
    """Accelerate through the gears, then brake, over and over."""
    rng = np.random.default_rng(seed)
    speed = np.tile(np.r_[np.linspace(120, 300, 80), np.linspace(300, 125, 14)], laps)
    brake = np.tile(np.r_[np.zeros(80, bool), np.ones(14, bool)], laps)
    gear = np.select([speed < 145, speed < 175, speed < 210, speed < 245, speed < 280], [3, 4, 5, 6, 7], 8)
    rpm = speed / pd.Series(gear).map(RATIOS).to_numpy()
    reported = np.r_[gear[:1], gear[:-1]]  # the gear is reported one sample late
    return pd.DataFrame({"Time": np.arange(len(speed)) * 0.25,
                         "Speed": (speed + rng.normal(0, 1, len(speed))).round(),
                         "Rpm": (rpm + rng.normal(0, 30, len(speed))).round(), "Gear": reported, "Brake": brake})


@pytest.fixture(scope="module")
def levels():
    healthy = []
    for seed in range(4):
        car = drive(seed)
        keep = monitored(car)
        healthy.append((car[keep], checks(car, gear_ratios(car))[keep]))
    return calibrate(healthy, allowed=1)


def test_learns_the_gear_ratios():
    ratios = gear_ratios(drive(0), needed=20)
    for gear, true in RATIOS.items():
        assert ratios[gear] == pytest.approx(true, rel=0.01)


def test_a_late_gear_report_is_not_mistaken_for_a_fault():
    car = drive(0)
    assert checks(car, gear_ratios(car))["Gap"][monitored(car)].max() < 6


@pytest.mark.parametrize("fault", FAULTS)
def test_every_fault_is_caught(levels, fault):
    car = drive(9)
    start = car["Time"][monitored(car)].iloc[600] + 0.01
    found = delays(car, fault, start, levels, np.random.default_rng(0), limit=120)
    assert found["Both together"] <= 60


def test_checks_never_look_ahead():
    car = drive(0)
    ratios, cut = gear_ratios(car), 3000
    whole, part = checks(car, ratios).iloc[:cut], checks(car.iloc[:cut], ratios)
    pd.testing.assert_frame_equal(whole, part)


def test_faults_leave_earlier_samples_alone():
    car = drive(0)
    for fault in FAULTS:
        changed = add_fault(car, fault, 500, np.random.default_rng(0))["Speed"] != car["Speed"]
        assert changed.any() and car["Time"][changed].min() >= 500


def test_alarm_level_respects_the_allowance():
    times = np.arange(0, 6000, 1.0)
    healthy = [(times, np.random.default_rng(s).normal(size=len(times))) for s in range(3)]
    level = alarm_level(healthy, allowed=2)
    assert false_alarms(healthy, level) <= 2
    assert len(alarms(np.array([0, 10, 50, 200.0]), np.array([True, True, True, True]))) == 2


def test_rarely_used_gears_are_not_trusted():
    car = drive(0)
    counts = gear_ratios(car, needed=1).index
    slow = car[(car["Gear"] != 3) | (car.index < 200)].reset_index(drop=True)
    assert 3 in counts and 3 in gear_ratios(slow, needed=1).index
    assert 3 not in gear_ratios(slow, needed=100).index


def test_slow_running_and_low_gears_are_unusual():
    car = drive(0)
    slow = car.assign(Speed=car["Speed"].where(car.index < 3000, car["Speed"] * 0.5))
    odd = unusual(slow, usual_speed=float(car["Speed"].median()))
    assert odd[3300:].all()
    high_gears = car["Gear"].rolling(10).min() > 3
    assert not odd[500:3000][high_gears[500:3000]].any()


def test_each_kind_of_running_uses_its_own_level():
    signs, odd = pd.DataFrame({"Jump": [10.0, 10.0]}), pd.Series([False, True])
    assert combined(signs, ({"Jump": 5}, {"Jump": 20}), odd).tolist() == [2, 0.5]
