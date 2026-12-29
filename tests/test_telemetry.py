"""Checks on simulated laps whose true time at every point is known."""

import json
import re
from urllib.parse import unquote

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


def test_a_stuck_speed_feed_is_noticed():
    times = np.arange(0, 80, 0.25)
    car = pd.DataFrame({"Time": times, "speed": (200 + 80 * np.sin(times / 4)).round(1)})
    assert not tm.frozen(car)
    car.loc[car["Time"].between(30, 36), "speed"] = 250.0
    assert tm.frozen(car)


def test_every_shared_part_of_qualifying_is_compared():
    times = pd.DataFrame({"Driver": ["AAA", "BBB", "CCC"], "Team": ["X", "X", "Y"],
                          "Q1": [81.0, 80.5, 82.0], "Q2": [80.0, 80.2, None], "Q3": [79.0, None, None]})
    found = [(kind, part, a["Driver"]) for kind, part, a, _ in tm.pairs(times, every=True)]
    assert found == [("Teammates", "Q1", "BBB"), ("Teammates", "Q2", "AAA"),
                     ("Front two", "Q1", "BBB"), ("Front two", "Q2", "AAA")]
    assert [part for _, part, *_ in tm.pairs(times)] == ["Q2", "Q2"]


def test_laps_downloaded_together_are_saved_apart(tmp_path, monkeypatch):
    start = pd.Timestamp("2024-06-01T14:00:00", tz="UTC").timestamp()
    laps = {1: (start + 20, 70.0), 2: (start + 60, 72.0), 3: (start + 3000, 71.0)}  # the last one is far away
    asked = []

    def find_lap(year, circuit, number, lap_time):
        begin, time = laps[number]
        return pd.Series(dtype=float), {"date>": tm._stamp(begin - 5), "date<": tm._stamp(begin + time + 5)}

    def download(url):
        asked.append(url)
        window = [pd.Timestamp(t).timestamp() for t in re.findall(r"=(\d{4}-[^&]+)", unquote(url))]
        ticks = np.arange(*window, 1.0)
        return json.dumps([{"driver_number": n, "date": tm._stamp(t) + "000+00:00"} for t in ticks for n in laps]).encode()

    monkeypatch.setattr(tm, "find_lap", find_lap)
    monkeypatch.setattr(tm.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(tm.openf1, "session_key", lambda *a: 7)
    monkeypatch.setattr(tm.openf1, "download", download)
    monkeypatch.setattr(tm.openf1, "CACHE", tmp_path)
    tm.prefetch(2024, "Test", [(n, time) for n, (_, time) in laps.items()])
    assert len(asked) == 4  # two windows from each of two feeds
    for number, (begin, time) in laps.items():
        window = find_lap(0, "", number, time)[1]
        saved = tm.openf1.get("car_data", session_key=7, driver_number=number, **window)
        assert set(saved["driver_number"]) == {number}
        assert len(saved) == pytest.approx(time + 10, abs=2)
    tm.prefetch(2024, "Test", [(1, 70.0)])
    assert len(asked) == 4  # nothing is asked for twice
