"""Checks against cases with an exact answer."""

import numpy as np
import pytest

from racelab import tracks
from racelab.laptime import G, Car, corner_speed, drive, lap_time, stack

AIR = 1.2


def ring(radius: float, step: float = 5.0) -> tuple[np.ndarray, np.ndarray]:
    n = int(2 * np.pi * radius / step)
    return np.full(n, 2 * np.pi * radius / n), np.full(n, 1 / radius)


def oval(straight: float, radius: float) -> np.ndarray:
    along, turn = np.arange(0, straight, 5.0), np.arange(0, np.pi, 5.0 / radius)
    top = np.column_stack([along, np.zeros(len(along))])
    bend = np.column_stack([straight + radius * np.sin(turn), radius * (1 - np.cos(turn))])
    half = np.vstack([top, bend])
    return tracks.resample(np.vstack([half, [straight, 2 * radius] - half]), 5.0)


def test_steady_corner_matches_the_formula():
    car = Car(downforce=0.0, drag=0.0)
    step, curvature = ring(50)
    assert drive(car, step, curvature, AIR) == pytest.approx(np.sqrt(car.grip * G * 50), rel=1e-6)


def test_enough_downforce_makes_a_corner_flat_out():
    assert corner_speed(Car(downforce=20.0), np.array([1 / 300]), AIR)[0] == 130


def test_top_speed_is_where_power_equals_drag():
    car = Car()
    step, curvature = np.full(4000, 5.0), np.zeros(4000)
    curvature[0] = 1 / 20
    assert drive(car, step, curvature, AIR).max() == pytest.approx((2 * car.power / (AIR * car.drag)) ** (1 / 3), rel=0.01)


def test_every_improvement_makes_the_lap_quicker():
    step, curvature = tracks.geometry(oval(600, 60))
    car = Car()
    better = [car] + [car.scaled(**{n: 1.02}) for n in ("grip", "downforce", "power", "traction", "braking")]
    better += [car.scaled(drag=0.98), car.scaled(mass=0.98)]
    times = lap_time(drive(stack(better), step, curvature, AIR), step)
    assert (times[1:] < times[0]).all()
    assert times[0] == pytest.approx(lap_time(drive(car, step, curvature, AIR), step))


def test_match_undoes_a_turn_a_slide_and_a_new_start():
    line = tracks.resample(np.column_stack([np.cos(t := np.linspace(0, 2 * np.pi, 400, endpoint=False)) * 500,
                                            np.sin(t) * 200 + 60 * np.cos(2 * t)]), 5.0)
    turned = np.roll(line, -100, axis=0) @ np.array([[0.6, 0.8], [-0.8, 0.6]]) + [50, -20]
    shift, error, _ = tracks.match(line, turned)
    assert error < 3
    assert shift == pytest.approx(1000 * 100 / len(line), abs=2)


def test_open_flap_raises_top_speed_only_where_it_is_open():
    car = Car(open_drag=0.8)
    step, curvature = tracks.geometry(oval(1500, 60))
    first_straight = np.arange(len(step)) < 1500 / 5
    shut, opened = (drive(car, step, curvature, AIR, flap) for flap in (None, first_straight))
    assert opened[first_straight].max() > shut[first_straight].max() + 1
    assert opened[~first_straight][60:].max() == pytest.approx(shut[~first_straight][60:].max(), abs=0.1)
