"""Checks on an oval, where the shortest line is known exactly."""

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
    fast, history = lines.fastest(circuit, car, AIR, [short, smooth])
    offsets = np.column_stack([np.zeros(len(short)), short, smooth, fast])
    step, curvature = lines.geometry(circuit, offsets)
    time = lines.times(circuit, offsets, car, AIR)
    assert step.sum(axis=0).argmin() == 1
    assert (step * curvature**2).sum(axis=0).argmin() == 2
    assert time.argmin() == 3 and time[3] < time[2] - 0.05
    assert (np.diff(history) <= 0).all()
    assert (np.abs(offsets) <= 4.0 + 1e-9).all()
    # The shortest way round an oval hugs the inside of both bends.
    assert step.sum(axis=0)[1] == pytest.approx(2 * 500 + 2 * np.pi * 56, rel=0.002)
