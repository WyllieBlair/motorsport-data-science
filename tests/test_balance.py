"""Handling balance, checked on a made-up car whose slip is known."""

import numpy as np
import pandas as pd
import pytest

from racelab import balance

G, RATE, RADIUS, STEER = 9.81, 60, 6_371_000, 60.0


def lap_file(path, extra: float = 0.0, nose: float = 0.0, climb: float = 1.0):
    """Three laps' worth of bends at a steady 40 m/s, some gentle and some hard.

    In the hard ones the wheel is turned by a known amount more, in degrees, and the
    nose points a known amount into the turn.
    """
    t = np.arange(0, 90, 1 / RATE)
    speed = np.full(len(t), 40.0)
    shape = np.sin(2 * np.pi * t / 15)
    hard = (t > 45).astype(float)
    side = shape * (6 + 10 * hard)
    rate = side / speed
    heading = np.cumsum(rate) / RATE
    way = np.tanh(side)  # the extra steering builds up with the turn, not in one step
    between = (heading + np.r_[heading[0], heading[:-1]]) / 2  # the way it goes from one sample to the next
    east, north = np.cumsum(speed * np.cos(between)) / RATE, np.cumsum(speed * np.sin(between)) / RATE
    wheel = STEER * rate / speed + np.radians(extra) * way * hard
    pd.DataFrame({
        "Speed": speed, "LapDistPct": np.linspace(0, 1, len(t)), "Brake": 0.0, "Throttle": 0.5,
        "SteeringWheelAngle": wheel, "LatAccel": side, "LongAccel": 0.0, "VertAccel": G * climb, "YawRate": rate,
        "Yaw": np.angle(np.exp(1j * (heading - np.pi / 2 + np.radians(nose) * way * hard))),
        "Lat": np.degrees(north / RADIUS), "Lon": np.degrees(east / RADIUS), "PositionType": 3,
    }).to_csv(path, index=False)
    return path


@pytest.mark.parametrize("extra", [-15.0, 0.0, 12.0])
def test_extra_steering_is_recovered_with_its_sign(tmp_path, extra):
    lap = balance.prepare(lap_file(tmp_path / "lap.csv", extra), 90)
    slope, straight = balance.gentle_steering([lap[lap.index < 44 * RATE]])
    assert slope == pytest.approx(STEER, rel=0.02)
    found = balance.extra_steering(lap, slope, straight)
    hard = (lap.index > 46 * RATE) & (lap["Side"].abs() > 1.2)
    assert np.median(found[hard]) == pytest.approx(extra, abs=0.6)


def test_nose_angle_is_recovered(tmp_path):
    lap = balance.prepare(lap_file(tmp_path / "lap.csv", nose=2.0), 90)
    hard = (lap.index > 46 * RATE) & (lap["Side"].abs() > 1.2)
    assert lap["Sideslip"][hard].median() == pytest.approx(2.0, abs=0.15)
    assert lap["Sideslip"][lap.index < 44 * RATE].abs().median() < 0.1


def test_grip_allows_for_the_road_pushing_harder(tmp_path):
    flat = balance.prepare(lap_file(tmp_path / "flat.csv"), 90)
    dip = balance.prepare(lap_file(tmp_path / "dip.csv", climb=1.25), 90)
    middle = slice(100, -100)
    assert (dip["Grip"] / flat["Grip"])[middle].median() == pytest.approx(0.8, abs=0.01)


def test_phases_follow_the_pedals(tmp_path):
    path = lap_file(tmp_path / "lap.csv")
    table = pd.read_csv(path)
    table.loc[:1799, ["Brake", "Throttle"]] = [0.5, 0.0]
    table.loc[1800:3599, "Throttle"] = 0.0
    table.loc[4500:, "Throttle"] = 1.0
    table.to_csv(path, index=False)
    lap = balance.prepare(path, 90)
    turning = lap["Side"].abs() * G >= balance.CORNERING
    assert set(lap["Phase"][~turning]) == {""}
    for rows, phase in ((slice(0, 1799), "Braking"), (slice(2701, 3599), "Off the pedals"),
                        (slice(3600, 4499), "Part throttle"), (slice(4500, None), "Full throttle")):
        assert set(lap["Phase"].loc[rows][turning.loc[rows]]) <= {phase}
