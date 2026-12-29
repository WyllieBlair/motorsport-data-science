"""Checks on an oval, where the shortest line is known exactly."""

from dataclasses import replace

import numpy as np
import pytest

from racelab import lines, tracks
from racelab.laptime import Car

AIR = 1.2


def oval(straight: float, radius: float) -> np.ndarray:
    along, turn = np.arange(0, straight, 5.0), np.arange(0, np.pi, 5.0 / radius)
    top = np.column_stack([along, np.zeros(len(along))])
    bend = np.column_stack([straight + radius * np.sin(turn), radius * (1 - np.cos(turn))])
    half = np.vstack([top, bend])
    return tracks.resample(np.vstack([half, [straight, 2 * radius] - half]), 5.0)


def track(centre: np.ndarray, half_width: float) -> lines.Track:
    ahead = np.roll(centre, -1, axis=0) - np.roll(centre, 1, axis=0)
    ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
    room = np.full(len(centre), half_width)
    return lines.Track("test", centre, np.column_stack([-ahead[:, 1], ahead[:, 0]]), -room, room)


def test_lines_order_as_they_should_and_stay_on_the_track():
    circuit, car = track(oval(500, 60), 4.0), Car()
    short, smooth = lines.shortest(circuit), lines.smoothest(circuit)
    fast, tried = lines.fastest(circuit, car, AIR, [short, smooth])
    offsets = np.column_stack([np.zeros(len(short)), short, smooth, fast])
    step, curvature = lines.geometry(circuit, offsets)
    time = lines.times(circuit, offsets, car, AIR)
    assert step.sum(axis=0).argmin() == 1
    assert (step * curvature**2).sum(axis=0).argmin() == 2
    assert time.argmin() == 3 and time[3] < time[2] - 0.05
    assert time[3] <= min(tried) + 1e-3
    assert (np.abs(offsets) <= 4.0 + 1e-9).all()
    # The shortest way round an oval hugs the inside of both bends.
    assert step.sum(axis=0)[1] == pytest.approx(2 * 500 + 2 * np.pi * 56, rel=0.002)


def test_a_car_slow_to_turn_cannot_flick_between_bends():
    circuit, car = track(oval(500, 60), 4.0), Car()
    smooth, slow = lines.smoothest(circuit), replace(car, agility=1.0)
    free, limited = (lines.fastest(circuit, c, AIR, [smooth])[0] for c in (car, slow))

    def turning(offset):  # the quickest change of turning speed, rad/s2
        speed = lines.speed(circuit, offset, slow, AIR)
        curvature = tracks.smooth(lines.geometry(circuit, offset[:, None])[1], lines.STEP, lines.SMOOTH)[:, 0]
        return (speed**2 * np.abs(np.roll(curvature, -1) - np.roll(curvature, 1)) / (2 * lines.STEP)).max()

    assert turning(limited) <= 1.1
    # The line found with the limit beats the other when both must obey it.
    either = lines.times(circuit, np.column_stack([free, limited]), slow, AIR)
    assert either[1] <= either[0]


def test_splicing_keeps_the_best_stretch_of_each_line():
    good = np.zeros(400)
    first, second = good.copy(), good.copy()
    first[:200], second[200:] = 1.0, 1.0
    joined = lines.splice([first, second], lambda offsets: (offsets**2).sum(axis=0))
    assert (joined**2).sum() < 0.1 * (first**2).sum()
