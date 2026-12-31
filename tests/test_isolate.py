"""Checks on a simulated car with three honest sensors, broken one at a time."""

import numpy as np
import pandas as pd
import pytest

from racelab import isolate
from racelab.isolate import FAULTS, Car, add_fault, judge, learn, readings, run_filters, suspicion, usual_evidence

RATIOS = {3: 0.014, 4: 0.017, 5: 0.020, 6: 0.023, 7: 0.026, 8: 0.029}
START, LEVEL = 900.01, 30.0


def drive(seed, laps=60, lag=0.3):
    """Accelerate through the gears, then brake, over and over, around a circle."""
    rng = np.random.default_rng(seed)
    speed = np.tile(np.r_[np.linspace(120, 300, 80), np.linspace(300, 125, 14)], laps)
    brake = np.tile(np.r_[np.zeros(80, bool), np.ones(14, bool)], laps)
    gear = np.select([speed < 145, speed < 175, speed < 210, speed < 245, speed < 280], [3, 4, 5, 6, 7], 8)
    time = np.arange(len(speed)) * 0.25
    along = np.r_[0, np.cumsum((speed[1:] + speed[:-1]) / 2 / 3.6 * 0.25)]
    seen = time[:-4] + 0.1
    # Positions are stamped late, by `lag` seconds, and scattered along the track.
    angle = (np.interp(seen, time, along) + rng.normal(0, 3, len(seen))) / 800
    return Car("made up", pd.DataFrame({
        "Time": time, "Speed": (speed + rng.normal(0, 1, len(speed))).round(),
        "Rpm": (speed / pd.Series(gear).map(RATIOS).to_numpy() + rng.normal(0, 30, len(speed))).round(),
        "Gear": gear, "Throttle": np.where(brake, 0, 100), "Brake": brake}),
        pd.DataFrame({"Time": seen + lag, "X": 800 * np.cos(angle), "Y": 800 * np.sin(angle), "Z": 0.0}))


@pytest.fixture(scope="module")
def healthy():
    car = drive(0)
    return car, learn(car)


def test_learns_the_gears_and_the_delay_between_the_feeds(healthy):
    _, known = healthy
    for gear, ratio in known.ratios.items():
        assert ratio == pytest.approx(RATIOS[gear] / 3.6, rel=0.01)
    assert known.lag == pytest.approx(0.3, abs=0.06)
    assert known.scale == pytest.approx(1, abs=0.02)


def test_a_healthy_car_raises_no_alarm(healthy):
    car, known = healthy
    evidence, speeds = run_filters([readings(car, known)])
    allowed = usual_evidence(evidence[0], np.arange(evidence.shape[1]) < 1500)
    assert suspicion(evidence, allowed[None]).max() < LEVEL
    assert np.abs(speeds[0, 100:, 0] * 3.6 - car.main["Speed"][100:]).median() < 1


def test_names_the_sensor_that_failed(healthy):
    car, known = healthy
    cases = [(sensor, fault) for sensor, faults in FAULTS.items() for fault in faults
             if fault in ("Stuck", "Dropout", "Reads low")]
    runs = [readings(add_fault(car, sensor, fault, START, np.random.default_rng(0)), known) for sensor, fault in cases]
    evidence, speeds = run_filters(runs)
    truth = car.main["Speed"].to_numpy() / 3.6
    allowed = usual_evidence(run_filters([readings(car, known)])[0][0], (car.main["Time"] < 600).to_numpy())
    for (sensor, _), run, suspects, speed in zip(cases, runs, suspicion(evidence, np.tile(allowed, (len(runs), 1))), speeds):
        verdict = judge(run, suspects, speed, START, LEVEL, truth)
        assert verdict.sensor == sensor
        assert verdict.alarm <= verdict.named <= 40
        assert verdict.error < 5  # km/h, although the failed sensor may read zero


def test_filters_only_wait_for_the_gear(healthy):
    car, known = healthy
    cut = 2000
    shorter = Car(car.name, car.main[:cut], car.position[car.position["Time"] <= car.main["Time"][cut - 1]])
    whole, part = (run_filters([readings(c, known)])[0] for c in (car, shorter))
    np.testing.assert_allclose(whole[:, :cut - isolate.GEAR_LAG], part[:, :cut - isolate.GEAR_LAG])


def test_recordings_of_different_lengths_do_not_affect_each_other(healthy):
    car, known = healthy
    run = readings(car, known)
    together, alone = run_filters([run[:800], run[:1500]])[0], run_filters([run[:800]])[0]
    np.testing.assert_allclose(together[0, :800], alone[0])


def test_faults_only_touch_one_sensor_after_the_start(healthy):
    car, _ = healthy
    for sensor, faults in FAULTS.items():
        for fault in faults:
            broken = add_fault(car, sensor, fault, START, np.random.default_rng(1))
            main, position = (broken.main != car.main).any(axis=1), (broken.position != car.position).any(axis=1)
            assert main.any() != position.any() and position.any() == (sensor == "Position")
            assert not main[car.main["Time"] < START].any() and not position[car.position["Time"] < START].any()


def test_rough_opening_laps_and_early_glitches_do_not_count_later():
    evidence = np.zeros((1, 400, 10))
    evidence[0, :, 6] = 0.5  # one hypothesis always fits a little better on this car
    evidence[0, 50, 6] = 200  # and there was one glitch on the opening laps
    learning = np.arange(400) < 200
    allowed = usual_evidence(evidence[0], learning)
    watched = suspicion(evidence, allowed[None], np.array([200]))
    assert watched.max() == 0
    assert suspicion(evidence, np.zeros((1, 9)), np.array([200])).max() == pytest.approx(100)
