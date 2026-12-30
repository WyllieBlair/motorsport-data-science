"""Checks on a made-up circuit driven by made-up laps, where the true centre and width are known."""

import numpy as np
import pandas as pd
import pytest

from racelab import circuits, tracks

HALF = 5.0  # metres from the centre to either edge


def circuit() -> np.ndarray:
    """A bean-shaped lap of about 1.8 km, evenly spaced."""
    turn = np.linspace(0, 2 * np.pi, 4000, endpoint=False)
    radius = 260 + 70 * np.cos(2 * turn) + 30 * np.sin(3 * turn)
    return tracks.resample(radius[:, None] * np.column_stack([np.cos(turn), np.sin(turn)]), 1.0)


def laps(count: int = 12) -> list[pd.DataFrame]:
    """Drivers wander across the track, up to its edges less half a car."""
    centre, rng, made = circuit(), np.random.default_rng(3), []
    ahead = np.roll(centre, -1, axis=0) - np.roll(centre, 1, axis=0)
    left = np.column_stack([-ahead[:, 1], ahead[:, 0]]) / np.linalg.norm(ahead, axis=1, keepdims=True)
    share = np.arange(len(centre)) / len(centre)
    for _ in range(count):
        waves = sum(np.sin(2 * np.pi * (k * share + rng.random())) for k in (2, 5, 9))
        where = centre + (HALF - circuits.HALF_CAR) * (waves / np.abs(waves).max())[:, None] * left
        made.append(pd.DataFrame({"LapDistPct": share, "PositionType": circuits.ON_TRACK,
                                  "Lon": 149 + np.degrees(where[:, 0] / circuits.EARTH) / np.cos(np.radians(-33)),
                                  "Lat": -33 + np.degrees(where[:, 1] / circuits.EARTH)}))
    return made


def test_centre_and_width_are_recovered_from_laps_that_wander():
    shape, truth = circuits.from_laps(laps()), circuit()
    moved = shape[:, :2] - shape[:, :2].mean(axis=0) + truth.mean(axis=0)
    away = np.linalg.norm(moved[:, None] - truth[None], axis=2).min(axis=1)
    assert away.max() < 0.7
    assert shape[:, 2:] == pytest.approx(HALF, abs=0.6)
    length = np.linalg.norm(np.roll(shape[:, :2], -1, axis=0) - shape[:, :2], axis=1).sum()
    assert length == pytest.approx(len(truth), rel=0.005)


def test_leaving_the_track_does_not_widen_it():
    driven = laps()
    off = driven[0]["LapDistPct"].between(0.4, 0.45)
    driven[0].loc[off, "Lat"] += np.degrees(30 / circuits.EARTH)
    driven[0].loc[off, "PositionType"] = 4
    where, on = circuits.lay_out(driven)
    middle, left, length = circuits.centre(circuits.lay_out(laps())[0])
    assert circuits.half_width(where, on, middle, left, length).max() < HALF + 1


def test_drawn_pieces_join_into_one_lap_with_the_given_width():
    around = np.linspace(0, 2 * np.pi, 41)
    ring = np.column_stack([150 + 0.003 * np.cos(around), 0.003 * np.sin(around)]).tolist()
    shape = circuits.from_ways([ring[:16], ring[15:]], 10)
    radius = np.linalg.norm(shape[:, :2], axis=1)
    assert radius == pytest.approx(np.radians(0.003) * circuits.EARTH, rel=0.02)
    assert (shape[:, 2:] == 5).all()
