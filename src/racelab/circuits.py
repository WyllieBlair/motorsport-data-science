"""Centre lines and widths of circuits that no racetrack database covers.

`from_laps` uses many laps of one circuit from iRacing. The simulator reports how
far round the centre of the track a car is, so cars at the same distance sit on
one line straight across the track. That gives the direction of the track, and
how a lap's length differs from the centre's in corners gives its place across.

`from_ways` uses drawings from OpenStreetMap, which hold no widths.

Both return x, y, width to the right and width to the left, in metres, as in the
TUM racetrack database.
"""

import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.sparse import csc_array, diags_array, hstack, vstack
from scipy.sparse.linalg import lsqr

from racelab import tracks

EARTH = 6_371_000
STEP = 5.0  # metres between points of the result
POINTS = 2000  # places round the lap at which laps are compared
HALF_CAR = 1.0  # metres
ON_TRACK = 3  # Garage 61's PositionType
REACH = 100  # metres of track that share one width
WIDEST = 80  # percentile that caps the width, because escape roads also count as track
AGREE = 40.0  # metres per lap, how far the sideways and the lengthways clue may each be out
DRAWN = 12.0  # metres, averaging width for hand-drawn lines


def flat(lon: np.ndarray, lat: np.ndarray, origin: tuple[float, float]) -> np.ndarray:
    """Metres east and north of an origin given as longitude and latitude."""
    return EARTH * np.radians(np.column_stack([(lon - origin[0]) * np.cos(np.radians(origin[1])), lat - origin[1]]))


def lay_out(laps: list[pd.DataFrame]) -> tuple[np.ndarray, np.ndarray]:
    """Every lap at the same places round the centre line, and whether it was on the track there."""
    origin = tuple(np.median(np.vstack([lap[["Lon", "Lat"]].to_numpy() for lap in laps]), axis=0))
    at = np.arange(POINTS) / POINTS
    where, on = [], []
    for lap in laps:
        share, first = np.unique(np.maximum.accumulate(lap["LapDistPct"].to_numpy()), return_index=True)
        points = flat(lap["Lon"].to_numpy()[first], lap["Lat"].to_numpy()[first], origin)
        good = (lap["PositionType"].to_numpy()[first] == ON_TRACK).astype(float)
        where.append(np.column_stack([np.interp(at, share, column, period=1) for column in points.T]))
        on.append(np.interp(at, share, good, period=1) > 0.99)
    return np.array(where), np.array(on)


def centre(where: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """The centre line, unit vectors to its left, and its length."""
    n = where.shape[1]
    mean = where.mean(axis=0)
    away = where - mean
    moved = (np.roll(mean, -1, axis=0) - np.roll(mean, 1, axis=0)) * n / 2  # metres per lap
    heading = np.unwrap(np.arctan2(moved[:, 1], moved[:, 0]))
    along, left = np.column_stack([np.cos(heading), np.sin(heading)]), np.column_stack([-np.sin(heading), np.cos(heading)])
    sideways, forward = (away * left).sum(axis=2), (away * along).sum(axis=2)
    lean = gaussian_filter1d((sideways * forward).mean(axis=0), 2, mode="wrap")
    heading = heading - np.arctan(lean / gaussian_filter1d((sideways**2).mean(axis=0), 2, mode="wrap"))
    along, left = np.column_stack([np.cos(heading), np.sin(heading)]), np.column_stack([-np.sin(heading), np.cos(heading)])

    # The centre is the mean path moved sideways by some offset. Its sideways movement
    # must vanish, and its forward movement must be the same everywhere: the lap length.
    turn = (np.roll(heading, -1) - np.roll(heading, 1) + np.pi) % (2 * np.pi) - np.pi
    turn = gaussian_filter1d(turn, 2, mode="wrap") * n / 2
    change = diags_array([np.ones(n - 1), -np.ones(n - 1), -np.ones(1), np.ones(1)],
                         offsets=[1, -1, n - 1, 1 - n], shape=(n, n)) * (n / 2)
    matrix = vstack([hstack([change, csc_array((n, 1))]),
                     hstack([diags_array(-turn), csc_array(-np.ones((n, 1)))])]).tocsc() / AGREE
    target = -np.concatenate([(moved * left).sum(axis=1), (moved * along).sum(axis=1)]) / AGREE
    scale = np.sqrt((matrix**2).sum(axis=0))
    found = lsqr(matrix @ diags_array(1 / scale), target, atol=1e-10, btol=1e-10, iter_lim=20000)[0] / scale
    return mean + found[:n, None] * left, left, float(found[n])


def half_width(where: np.ndarray, on: np.ndarray, middle: np.ndarray, left: np.ndarray, length: float) -> np.ndarray:
    """From the centre to either edge, from how far out any lap went nearby.

    Drivers only use all of the track around corners. Where they stay in the middle,
    the circuit's usual width is taken instead.
    """
    step = length / len(middle)
    out = np.abs(((where - middle) * left).sum(axis=2))
    furthest = np.where(on, out, 0).max(axis=0)
    near = maximum_filter1d(furthest, int(REACH / step), mode="wrap")
    near = np.clip(near, np.median(near), np.percentile(near, WIDEST))
    return gaussian_filter1d(near, 20 / step, mode="wrap") + HALF_CAR


def from_laps(laps: list[pd.DataFrame]) -> np.ndarray:
    where, on = lay_out(laps)
    middle, left, length = centre(where)
    width = half_width(where, on, middle, left, length)
    return tracks.resample(np.column_stack([middle, width, width]), STEP)


def from_ways(ways: list[list[list[float]]], width: float) -> np.ndarray:
    """One closed lap from drawn pieces in driving order, each a list of longitude and latitude."""
    joined = np.vstack([np.array(way)[:-1] for way in ways])  # each piece starts where the last one ends
    points = flat(joined[:, 0], joined[:, 1], tuple(joined.mean(axis=0)))
    line = tracks.smooth(tracks.resample(points, STEP), STEP, DRAWN)
    return np.column_stack([line, np.full((len(line), 2), width / 2)])
