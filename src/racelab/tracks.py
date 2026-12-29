"""Circuit centre lines, widths and racing lines from the TUM racetrack database (LGPL-3.0).

https://github.com/TUMFTM/racetrack-database, downloaded once to data/tracks.
"""

import io
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter1d

from racelab.openf1 import download

CACHE = Path(__file__).parents[2] / "data" / "tracks"
# Pinned, so the results cannot change if the database does.
COMMIT = "e59595d1f3573b30d1ded6a08984935b957688e0"
URL = f"https://raw.githubusercontent.com/TUMFTM/racetrack-database/{COMMIT}"

EVEN = 1000  # points used to compare two lines

# OpenF1's circuit names, where a circuit is in both sources.
NAMES = {
    "Sakhir": "Sakhir", "Melbourne": "Melbourne", "Suzuka": "Suzuka", "Shanghai": "Shanghai",
    "Montreal": "Montreal", "Catalunya": "Catalunya", "Spielberg": "Spielberg",
    "Silverstone": "Silverstone", "Hungaroring": "Budapest", "Spa-Francorchamps": "Spa",
    "Zandvoort": "Zandvoort", "Monza": "Monza", "Austin": "Austin", "Mexico City": "MexicoCity",
    "Interlagos": "SaoPaulo", "Yas Marina Circuit": "YasMarina",
}


def read(kind: str, circuit: str) -> np.ndarray:
    """kind is 'tracks' (x, y, width right, width left) or 'racelines' (x, y), in metres."""
    name = NAMES.get(circuit, circuit)
    path = CACHE / f"{kind}-{name}.csv"
    if not path.exists():
        body = download(f"{URL}/{kind}/{name}.csv")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    return np.loadtxt(io.BytesIO(path.read_bytes()), delimiter=",")


def resample(points: np.ndarray, step: float) -> np.ndarray:
    """Points evenly spaced along the smooth closed curve through the given ones."""
    closed = np.vstack([points, points[:1]])
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))]
    curve = CubicSpline(along, closed, bc_type="periodic")
    fine = np.linspace(0, along[-1], 20 * len(points) + 1)
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(curve(fine), axis=0), axis=1))]
    count = int(round(length[-1] / step))
    return curve(np.interp(np.linspace(0, length[-1], count, endpoint=False), length, fine))


def geometry(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Distance to the next point, and curvature (1/m, left positive), of a closed line."""
    ahead, behind = np.roll(points, -1, axis=0), np.roll(points, 1, axis=0)
    out, back = ahead - points, points - behind
    step = np.linalg.norm(out, axis=1)
    cross = back[:, 0] * out[:, 1] - back[:, 1] * out[:, 0]
    # The circle through three neighbouring points.
    curvature = 2 * cross / (np.linalg.norm(back, axis=1) * step * np.linalg.norm(ahead - behind, axis=1))
    return step, curvature


def smooth(values: np.ndarray, step: float, width: float) -> np.ndarray:
    """Average round a closed line, with a bell-shaped weight of the given width in metres."""
    return gaussian_filter1d(values, width / step, axis=0, mode="wrap")


def match(line: np.ndarray, target: np.ndarray, count: int = EVEN) -> tuple[int, float, np.ndarray]:
    """Turn and slide one closed line onto another.

    Returns which of count even points of line meets the target's first point,
    the typical distance between the two in metres, and line's points moved onto target.
    """
    def even(points: np.ndarray) -> np.ndarray:
        closed = np.vstack([points, points[:1]])
        along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))]
        at = np.linspace(0, along[-1], count, endpoint=False)
        return np.interp(at, along, closed[:, 0]) + 1j * np.interp(at, along, closed[:, 1])

    a, b = even(line), even(target)
    centre_a, centre_b = a.mean(), b.mean()
    # How well the shapes agree for every starting point at once.
    agreement = np.fft.ifft(np.fft.fft(a - centre_a) * np.conj(np.fft.fft(b - centre_b)))
    shift = int(np.abs(agreement).argmax())
    turn = np.conj(agreement[shift]) / np.abs(agreement[shift])
    moved = (np.roll(a, -shift) - centre_a) * turn + centre_b
    return shift, float(np.sqrt((np.abs(moved - b) ** 2).mean())), np.column_stack([moved.real, moved.imag])
