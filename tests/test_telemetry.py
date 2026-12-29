"""Checks on simulated laps whose true time at every point is known."""

import numpy as np
import pandas as pd
import pytest

from racelab import telemetry as tm

LENGTH = 5000.0


def truth(grip: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Distance, time and speed of a lap with eight corners taken at a given grip."""
    s = np.linspace(0, LENGTH, 20001)
    v = 80 - (52 - 20 * (grip - 1)) * np.cos(np.pi * s / LENGTH * 8) ** 16
    v = np.where((s < 200) | (s > LENGTH - 200), 80, v)
    t = np.r_[0, np.cumsum(np.diff(s) * 2 / (v[1:] + v[:-1]))]
    return s, t, v


def record(driver: str, grip: float, clock: float, rng) -> tm.Lap:
    """What the feed would show: 4 samples a second, late or early by up to 0.1 s."""
    s, t, v = truth(grip)
    s = np.r_[s[:-1] - LENGTH, s, s[1:] + LENGTH]
    lap_time = t[-1]
    t = np.r_[t[:-1] - lap_time, t, t[1:] + lap_time]
    v = np.r_[v[:-1], v, v[1:]]

    def samples():
        stamped = np.arange(-5, lap_time + 5, 0.25)
        return stamped - clock, stamped + rng.uniform(-0.1, 0.1, len(stamped))

    stamped, real = samples()
    speed = np.interp(real, t, v)
    slowing = np.interp(real, t, np.gradient(v, t)) < -5
    car = pd.DataFrame({"Time": stamped, "Speed": np.round(speed * 3.6) / 3.6,
                        "Throttle": np.where(slowing, 0, 100), "Brake": slowing, "Flap": False})
    stamped, real = samples()
    angle = 2 * np.pi * np.interp(real, t, s) / LENGTH
    radius = LENGTH / (2 * np.pi)
    position = pd.DataFrame({"Time": stamped, "X": radius * np.cos(angle),
                             "Y": radius * np.sin(angle), "Z": 0.0})
    return tm.Lap(driver, np.interp([0, 1700, 3300, LENGTH], s, t), car, position)


@pytest.fixture(scope="module")
def session():
    rng = np.random.default_rng(1)
    grips = np.linspace(1.0, 1.1, 10)
    return tm.rebuild([record(f"D{i}", g, rng.normal(0, 0.2), rng) for i, g in enumerate(grips)])


def test_reference_line_has_the_right_length(session):
    assert session.reference.length == pytest.approx(LENGTH, rel=0.005)


def test_sector_lines_are_predicted_before_they_are_used(session):
    assert np.sqrt((session.check**2).mean()) < 0.02


def test_rebuilt_laps_are_close_to_the_truth(session):
    for lap, trace, grip in zip(session.laps, session.traces, np.linspace(1.0, 1.1, 10)):
        s, t, _ = truth(grip)
        assert trace.time[-1] == lap.duration
        error = trace.time - np.interp(session.grid * LENGTH / session.grid[-1], s, t)
        assert np.sqrt((error**2).mean()) < 0.03


def test_gain_is_found_where_it_was_made(session):
    """The two cars differ only in the corners, and most at the lowest speeds."""
    gains = tm.zone_gains(session.traces[-1], session.traces[0], tm.speed_zones(session.traces))["Gain"]
    gap = session.laps[0].duration - session.laps[-1].duration
    assert gains.sum() == pytest.approx(gap)
    assert gains.idxmax() == tm.ZONES[0]
    assert abs(gains[tm.ZONES[3]]) < 0.15 * gap


def test_clock_errors_hurt_pedal_split_more_than_speed_bands(session):
    rng = np.random.default_rng(0)
    speed, pedals = (tm.split_error(session, 0, 9, zone(session.traces), 5, rng)
                     for zone in (tm.speed_zones, tm.pedal_zones))
    assert speed.max() < pedals.max()


def test_last_shared_segment():
    a = pd.Series({"Q1": 80.0, "Q2": 79.0, "Q3": np.nan})
    b = pd.Series({"Q1": 80.1, "Q2": 79.5, "Q3": 78.0})
    assert tm.last_shared_segment(a, b) == "Q2"
