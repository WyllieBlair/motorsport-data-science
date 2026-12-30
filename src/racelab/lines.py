"""Shortest, smoothest and fastest lines round a circuit.

A line is described by how far it sits to the left of the centre line at each
point, in metres. Every line keeps half a car's width inside the track edges.
"""

from dataclasses import dataclass, replace
from functools import partial

import numpy as np
from scipy.sparse import csc_array, diags_array, eye_array, vstack
from scipy.sparse.linalg import spsolve

from racelab import tracks
from racelab.laptime import Car, drive, lap_time

STEP = 5.0  # metres between points
HALF_CAR = 1.0  # metres
SMOOTH = 8.0  # metres, averaging width of the curvature, as in the lap time simulation
STEER = 100.0  # seconds, the penalty on turns too quick for the car to follow
SMOOTH_CENTRE = 6.0  # metres, averaging width of the drawn centre line
SMOOTH_WIDTH = 15.0  # metres, averaging width of the track widths, which were read from photographs
EASED = [1e3, 8.0, 3.0]  # rad/s2, looser limits on changes of direction to solve first
NUDGE = 0.001  # metres, for measuring how lap time changes with the line


@dataclass
class Track:
    name: str
    centre: np.ndarray
    left: np.ndarray  # unit vectors pointing left
    low: np.ndarray  # furthest right a line may go, metres, negative
    high: np.ndarray  # furthest left
    flap: np.ndarray | None = None  # where DRS is open

    def points(self, offset: np.ndarray) -> np.ndarray:
        return self.centre + offset[:, None] * self.left


def load(name: str) -> Track:
    return prepare(name, tracks.read("tracks", name))


def prepare(name: str, raw: np.ndarray) -> Track:
    """A track from its centre line and widths: x, y, right, left, in metres.

    The drawn centre line is a little jagged, so it is smoothed and the edges are kept in place.
    """
    even = tracks.resample(raw, STEP)  # the widths are carried along as two more coordinates
    centre = tracks.smooth(even[:, :2], STEP, SMOOTH_CENTRE)
    right, left_width = tracks.smooth(even[:, 2:], STEP, SMOOTH_WIDTH).T
    ahead = np.roll(centre, -1, axis=0) - np.roll(centre, 1, axis=0)
    ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
    left = np.column_stack([-ahead[:, 1], ahead[:, 0]])
    moved = ((centre - even[:, :2]) * left).sum(axis=1)
    return Track(name, centre, left, HALF_CAR - right - moved, left_width - HALF_CAR - moved)


def geometry(track: Track, offsets: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Step and curvature of many lines at once, one per column. The curvature is not smoothed."""
    points = track.centre[:, None, :] + offsets[:, :, None] * track.left[:, None, :]
    ahead, behind = np.roll(points, -1, axis=0), np.roll(points, 1, axis=0)
    out, back, across = ahead - points, points - behind, ahead - behind
    step = np.hypot(out[..., 0], out[..., 1])
    cross = back[..., 0] * out[..., 1] - back[..., 1] * out[..., 0]
    return step, 2 * cross / (np.roll(step, 1, axis=0) * step * np.hypot(across[..., 0], across[..., 1]))


def times(track: Track, offsets: np.ndarray, car: Car, density: float) -> np.ndarray:
    step, curvature = geometry(track, offsets)
    return lap_time(drive(car, step, tracks.smooth(curvature, STEP, SMOOTH), density, track.flap), step)


def weave(track: Track, offsets: np.ndarray) -> np.ndarray:
    """How much curvature the smoothing removes: a real car could not follow it."""
    step, curvature = geometry(track, offsets)
    return (step * (curvature - tracks.smooth(curvature, STEP, SMOOTH)) ** 2).sum(axis=0)


def speed(track: Track, offset: np.ndarray, car: Car, density: float) -> np.ndarray:
    step, curvature = geometry(track, offset[:, None])
    return drive(car, step, tracks.smooth(curvature, STEP, SMOOTH), density, track.flap)[:, 0]


def _ahead(n: int):
    """A matrix that gives the next point of the closed lap."""
    return diags_array([np.ones(n - 1), np.ones(1)], offsets=[1, 1 - n], shape=(n, n)).tocsr()


def bounded(hessian, slope: np.ndarray, low: np.ndarray, high: np.ndarray) -> np.ndarray:
    """Minimise x' hessian x / 2 - slope' x with low < x < high, by an interior point method.

    The walls push back with forces a and b, which are relaxed until only the
    walls that are really touched still push.
    """
    x = (low + high) / 2
    a = b = np.full(len(x), max(np.abs(hessian @ x - slope).mean(), 1e-12))
    scale = max(np.abs(slope).max(), 1e-12)
    for _ in range(100):
        gap = (a @ (x - low) + b @ (high - x)) / (2 * len(x))
        uneven = hessian @ x - slope - a + b
        if gap < 1e-9 * scale and np.abs(uneven).max() < 1e-7 * scale:
            break
        aim = 0.1 * gap
        dx = spsolve(hessian + diags_array(a / (x - low) + b / (high - x)),
                     -uneven + (aim / (x - low) - a) - (aim / (high - x) - b))
        da = (aim - a * dx) / (x - low) - a
        db = (aim + b * dx) / (high - x) - b
        moves = np.concatenate([dx / (low - x), dx / (high - x), -da / a, -db / b])
        size = min(1.0, 0.99 / max(moves.max(), 1e-12))
        x, a, b = x + size * dx, a + size * da, b + size * db
        # Rounding must not put a point exactly on a wall.
        x = np.clip(x, low + 1e-12 * (high - low), high - 1e-12 * (high - low))
    return x


def shortest(track: Track, passes: int = 5) -> np.ndarray:
    """Least distance. Dividing each step by its last length turns squares into lengths."""
    n = len(track.centre)
    offset = np.zeros(n)
    for _ in range(passes):
        points = track.points(offset)
        step = np.linalg.norm(np.roll(points, -1, axis=0) - points, axis=1)
        out = diags_array(step**-0.5) @ (_ahead(n) - eye_array(n))
        matrix = vstack([out @ diags_array(track.left[:, i]) for i in (0, 1)]).tocsc()
        target = -np.concatenate([out @ track.centre[:, i] for i in (0, 1)])
        offset = bounded((matrix.T @ matrix).tocsc(), matrix.T @ target, track.low, track.high)
    return offset


def bend(track: Track, offset: np.ndarray):
    """A matrix and a constant that give curvature near a line, as matrix @ offset + constant.

    Curvature is how much the direction changes from one step to the next. Each
    row is scaled by the root of its step, so its squares add up like an integral.
    """
    n = len(track.centre)
    points = track.points(offset)
    out = np.roll(points, -1, axis=0) - points
    step = np.linalg.norm(out, axis=1)
    along = out / step[:, None] + np.roll(out / step[:, None], 1, axis=0)
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    direction = diags_array(1 / step) @ (_ahead(n) - eye_array(n))
    turn = diags_array(((step + np.roll(step, 1)) / 2) ** -0.5) @ (direction - _ahead(n).T @ direction)
    across = diags_array(-along[:, 1]) @ turn, diags_array(along[:, 0]) @ turn
    return (sum(across[i] @ diags_array(track.left[:, i]) for i in (0, 1)).tocsc(),
            sum(across[i] @ track.centre[:, i] for i in (0, 1)))


def improve(track: Track, offset: np.ndarray, measure, steer: float,
            rounds: int) -> tuple[np.ndarray, np.ndarray]:
    """Lower measure + steer * weave from a starting line. Returns the line and the score after each round.

    measure takes many lines at once. Each round finds how it changes as each
    point of the line moves, then takes the step that promises most for a given
    change of curvature.
    """
    def score(offsets: np.ndarray) -> np.ndarray:
        return measure(offsets) + steer * weave(track, offsets)

    n, caution, slope = len(offset), 1.0, None
    best = score(offset[:, None])[0]
    history = [best]
    left_over = csc_array(np.eye(n) - tracks.smooth(np.eye(n), STEP, SMOOTH))
    for _ in range(rounds):
        if slope is None:
            matrix, constant = bend(track, offset)
            quick = left_over @ matrix
            moved = measure(offset[:, None] + NUDGE * np.eye(n))
            slope = ((moved - measure(offset[:, None])) / NUDGE
                     + 2 * steer * (quick.T @ (left_over @ (matrix @ offset + constant))))
            hessian, fixed = (matrix.T @ matrix).tocsc(), 2 * steer * (quick.T @ quick).tocsc()
        step = bounded((hessian * caution + fixed + 1e-9 * eye_array(n)).tocsc(), -slope,
                       track.low - offset, track.high - offset)
        sizes = np.array([1.0, 0.5, 0.25, 0.1])
        tried = score(offset[:, None] + sizes * step[:, None])
        if tried.min() < best * (1 - 1e-7):
            offset, best, slope = offset + sizes[tried.argmin()] * step, tried.min(), None
            caution *= 0.5 if tried.argmin() == 0 else 1.0
        else:
            caution *= 4
            if caution > 1e9:
                break
        history.append(best)
    return offset, np.array(history)


def splice(offsets: list[np.ndarray], score) -> np.ndarray:
    """Join the best stretches of several lines into one, blending over the joins."""
    n = len(offsets[0])
    best = min(offsets, key=lambda o: score(o[:, None])[0])
    lowest = score(best[:, None])[0]
    windows = []
    for length in (800, 400, 200):
        reach = length / STEP
        for middle in np.arange(0, n, reach / 2):
            away = np.abs((np.arange(n) - middle + n / 2) % n - n / 2)
            windows.append(np.clip(2 - 2 * away / reach, 0, 1))  # level in the middle half, then down to nothing
    windows = np.column_stack(windows)
    while True:
        tried = np.hstack([best[:, None] + windows * (o - best)[:, None] for o in offsets if o is not best])
        scores = score(tried)
        if scores.min() > lowest - 1e-4:
            return best
        best, lowest = tried[:, scores.argmin()], scores.min()


def smoothest(track: Track, passes: int = 8) -> np.ndarray:
    """Least total squared curvature."""
    offset = np.zeros(len(track.centre))
    for _ in range(passes):
        matrix, constant = bend(track, offset)
        best = bounded((matrix.T @ matrix).tocsc(), -(matrix.T @ constant), track.low, track.high)
        offset += 0.7 * (best - offset)  # part of the way, because the matrix is only right nearby

    def squared(offsets: np.ndarray) -> np.ndarray:
        step, curvature = geometry(track, offsets)
        return (step * curvature**2).sum(axis=0)

    # The matrix ignores that a wider line is also longer, so finish on the exact measure.
    return improve(track, offset, squared, 0.0, 30)[0]


def fastest(track: Track, car: Car, density: float, starts: list[np.ndarray],
            rounds: int = 80) -> tuple[np.ndarray, list[float]]:
    """Least lap time in the car model. Returns the line and the lap time each search reached alone.

    The score adds a penalty on weaving, which the car model alone would not notice.
    A tight limit on changes of direction leaves many poor lines that no small move
    improves. So the limit is tightened step by step, and the best stretches of
    every search are joined and searched once more.
    """
    def measure(offsets: np.ndarray, car: Car = car) -> np.ndarray:
        return times(track, offsets, car, density)

    def score(offsets: np.ndarray) -> np.ndarray:
        return measure(offsets) + STEER * weave(track, offsets)

    stages = [replace(car, agility=a) for a in EASED if a > car.agility] + [car]
    found = []
    for offset in starts:
        for stage in stages:
            offset = improve(track, offset, partial(measure, car=stage), STEER, rounds)[0]
        found.append(offset)
    joined = splice(found, score) if len(found) > 1 else found[0]
    return improve(track, joined, measure, STEER, rounds)[0], [float(t) for t in measure(np.column_stack(found))]


def blend(track: Track, car: Car, density: float, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The best of ten even mixes of two lines, a good place to start a search."""
    mixes = np.column_stack([a + m * (b - a) for m in np.linspace(0, 1, 11)])
    return mixes[:, (times(track, mixes, car, density) + STEER * weave(track, mixes)).argmin()]
