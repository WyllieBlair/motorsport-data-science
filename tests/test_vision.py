"""Checks with a made-up camera and a stand-in for the detection network."""

import numpy as np
import pytest

from racelab.vision import LOST, anchors, decode, follow, smooth, undistort

CAMERA = {"fx": 1000.0, "fy": 1000.0, "cx": 500.0, "cy": 300.0, "distortion": [-0.2, 0.05, 0.001, -0.002]}
BAND = (100, 500)


def test_anchors_match_the_network_and_zero_offsets_return_them():
    base = anchors()
    assert base.shape == (37629, 4)  # one row per network output
    box = decode(np.zeros((1, 4)), base[:1])[0]
    assert box == pytest.approx([-8, -8, 16, 16])  # 24 pixels wide around the first cell at 4, 4


def test_undistort_reverses_the_lens():
    k1, k2, p1, p2 = CAMERA["distortion"]
    x, y = np.array([0.0, 0.3, -0.4]), np.array([0.1, -0.2, 0.25])
    r2 = x**2 + y**2
    bend = 1 + k1 * r2 + k2 * r2**2
    u = 500 + 1000 * (x * bend + 2 * p1 * x * y + p2 * (r2 + 2 * x**2))
    v = 300 + 1000 * (y * bend + p1 * (r2 + 2 * y**2) + 2 * p2 * x * y)
    back = undistort(u, v, CAMERA)
    assert back[0] == pytest.approx(x, abs=1e-6) and back[1] == pytest.approx(y, abs=1e-6)


def test_smoothing_follows_a_closing_gap_past_wild_values():
    times = np.arange(0, 6, 0.1)
    gap = 100 - 8 * times
    seen = gap.copy()
    seen[[20, 33, 34]] = [300, 10, 12]
    out = smooth(times, seen, times)
    assert np.isnan(out[:4]).all()
    assert out[10:] == pytest.approx(gap[10:], abs=0.5)
    assert smooth(times[:40], seen[:40], times[:40]) == pytest.approx(out[:40], nan_ok=True)  # no peeking ahead


def frame_with_car(left, size=40):
    """An empty road with a bright car, twice as wide as it is high."""
    frame = np.zeros((600, 1200))
    if left is not None:
        frame[300:300 + size, left:left + 2 * size] = 1
    return frame


def bright_box(score):
    def best_box(crop):
        rows, cols = np.nonzero(crop)
        if not len(rows):
            return np.array([0.01, 0, 0, 10, 10], dtype=float)
        return np.array([score, cols.min(), rows.min(), cols.max() + 1, rows.max() + 1], dtype=float)
    return best_box


def test_follow_finds_a_moving_car_and_rejects_a_sudden_change_of_size():
    lefts = [400, 410, 420, 430]
    frames = [frame_with_car(x) for x in lefts]
    hits = list(follow(np.arange(4) * 0.1, frames, BAND, bright_box(0.6)))
    assert all(good for _, good in hits)
    assert [hit[1] for hit, _ in hits] == lefts
    frames[2] = frame_with_car(420, size=20)
    assert [good for _, good in follow(np.arange(4) * 0.1, frames, BAND, bright_box(0.6))] == [True, True, False, True]


def test_a_weak_match_keeps_a_car_but_does_not_start_one():
    frames = [frame_with_car(400)] * 2
    assert not any(good for _, good in follow([0, 0.1], frames, BAND, bright_box(0.25)))
    scores = iter([0.6] * 9 + [0.25] * 99)
    changing = lambda crop: bright_box(next(scores))(crop)  # noqa: E731
    assert [good for _, good in follow([0, 0.1, 0.2 + LOST], [frames[0]] * 3, BAND, changing)] == [True, True, False]
