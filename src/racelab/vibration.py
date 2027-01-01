"""Spotting a failing bearing from its vibration: one record per recording, and three ways of raising an alarm.

Everything a method knows about a bearing comes from that bearing's own past, as it would on a machine. Its first
recordings, when it is new, say what normal is. That is the commissioning window.
"""

import io
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import hilbert, resample_poly, welch
from scipy.stats import kurtosis, skew

RATE = 25600  # samples a second, for every rig
ORDERS = np.arange(0.5, 20.01, 0.5)  # multiples of the shaft's speed
RECORD = "https://zenodo.org/api/records/25391974/files/cross_rig_rul_transfer_v1.0.zip/content"
FOLDER = "cross_rig_rul_transfer_v1.0/data/"
TABLES = {"dev": "dev_X", "pb": "conf_X_pb", "small": "conf_X_small"}
SLOWEST = 0.5  # of the usual speed. Below this the rig was warming up or standing still
SMOOTH, IN_A_ROW = 5, 5  # an alarm needs the middle of five recordings over the limit, five times in a row
LEVEL = 16  # the column holding overall vibration


# One recording -----------------------------------------------------------------------------------------------------


def measure(signal, rate: int, shaft_hz: float) -> np.ndarray:
    """The 109 numbers that describe one recording, worked out the same way as the published ones."""
    x = np.asarray(signal, float)
    x = x - x.mean()
    if rate != RATE:
        common = np.gcd(rate, RATE)
        x = resample_poly(x, RATE // common, rate // common)
        x = x - x.mean()
    f, power = welch(x, fs=RATE, nperseg=512)
    edges = np.linspace(0, RATE / 2, 65)
    bands = [np.log10(power[(f >= a) & (f < b)].mean() + 1e-20) for a, b in zip(edges, edges[1:])]
    rms, peak = np.sqrt(np.mean(x**2)), np.abs(x).max()
    f, swell = envelope(x, RATE)
    beats = []
    for order in ORDERS:
        width = max(0.02 * order * shaft_hz, 1.5 * f[1])
        beats.append(np.log10(swell[np.abs(f - order * shaft_hz) <= width].max() + 1e-20))
    return np.array([*bands, np.log10(rms), np.log10(peak), kurtosis(x), skew(x), peak / rms, *beats])


def envelope(x, rate: int) -> tuple[np.ndarray, np.ndarray]:
    """How strongly the vibration swells and fades at each frequency. A damaged spot does it once each time it is hit."""
    swell = np.abs(hilbert(x))
    swell = (swell - swell.mean()) * np.hanning(len(swell))
    return np.fft.rfftfreq(len(x), 1 / rate), np.abs(np.fft.rfft(swell)) / len(swell)


def fault_orders(balls: int, ball: float, pitch: float) -> dict[str, float]:
    """How many times per turn of the shaft each part of a bearing is hit, if it is damaged."""
    r = ball / pitch
    return {"outer": balls / 2 * (1 - r), "inner": balls / 2 * (1 + r), "ball": (1 - r * r) / (2 * r)}


# Every bearing -----------------------------------------------------------------------------------------------------


@dataclass
class Bearing:
    name: str
    rig: str
    minutes: np.ndarray  # since the start
    turning: np.ndarray  # speed and load, one row per recording
    x: np.ndarray  # what was measured, one row per recording
    new: int  # recordings in the commissioning window

    def __len__(self):
        return len(self.x)


def download(folder: Path, url: str = RECORD, name: str = "cross-rig-features.zip") -> Path:
    path = Path(folder) / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        for wait in (5, 20, 60, 0):  # Zenodo asks busy visitors to wait
            try:
                with urllib.request.urlopen(url, timeout=600) as reply:
                    path.write_bytes(reply.read())
                break
            except urllib.error.HTTPError as error:
                if error.code != 429 or not wait:
                    raise
                time.sleep(wait)
    return path


def shrink(raw: np.ndarray) -> np.ndarray:
    """57 numbers from the 109: 16 wider bands, level, and how strongly it beats at each multiple of shaft speed."""
    bands = raw[:, :64].reshape(len(raw), 16, 4).mean(2)
    return np.column_stack([bands, raw[:, 64], raw[:, 69:]])


def load(folder: Path) -> dict[str, Bearing]:
    rows, raws = [], []
    with zipfile.ZipFile(download(folder)) as z:
        for key, name in TABLES.items():
            raws.append(np.load(io.BytesIO(z.read(f"{FOLDER}{name}.npy"))))
            rows.append(pd.read_csv(io.BytesIO(z.read(f"{FOLDER}{name.replace('_X', '_meta')}.csv"))))
    table, x = pd.concat(rows, ignore_index=True), shrink(np.concatenate(raws).astype(float))
    table["name"] = table.bearing.str.replace("PB_", "").str.replace(r"^Bearing", "FEMTO ", regex=True)
    table["name"] = table.name.str.replace("XJ_Bearing", "XJTU ").str.replace("_", "-")
    found = {}
    for name, part in table.groupby("name", sort=False):
        speed, rows = part.rpm.to_numpy(float), part.index.to_numpy()
        measured = x[rows]
        if name == "B04":  # its speed was recorded at half the speed that was set, so its multiples are out by two
            speed = speed * 2
            right = np.full((len(rows), len(ORDERS)), np.nan)
            right[:, :20] = measured[:, 17 + 1 :: 2]
            measured = np.column_stack([measured[:, :17], right])
        kept = speed >= SLOWEST * np.median(speed)
        minutes = part.t_min.to_numpy(float)[kept]
        minutes = minutes - minutes[0]
        weight = part.load_N.fillna(1)  # one rig doesn't give its load, which never changed
        window = 15 if np.median(np.diff(minutes)) <= 1.01 else 24 * 60
        found[name] = Bearing(name, part.dataset.iloc[0].rstrip("123").removesuffix("-SY"), minutes, np.column_stack([speed, weight])[kept],
                              measured[kept], max(15, int((minutes < window).sum())))
    return found


# Three ways of saying how far from normal ----------------------------------------------------------------------------


def from_new(b: Bearing, floor: float = 0.05, strength: float = 3.0) -> np.ndarray:
    """Each number as a distance from what this bearing gave when new, allowing for speed and load."""
    turning = b.turning[: b.new]
    scale = np.maximum(turning.std(0), 0.02 * turning.mean(0))
    z = (b.turning - turning.mean(0)) / scale
    design = np.column_stack([np.ones(len(z)), z, z[:, 0] ** 2])
    first = design[: b.new]
    hold = np.diag([0, strength, strength, strength])
    fit = np.linalg.solve(first.T @ first + hold, first.T @ b.x[: b.new])
    left = b.x - design @ fit
    return np.clip(np.nan_to_num(left / (left[: b.new].std(0) + floor)), -30, 30)


def level_score(b: Bearing) -> np.ndarray:
    """What a plain vibration limit watches: how many deviations above new the overall level is."""
    level = b.x[:, LEVEL]
    return (level - level[: b.new].mean()) / (level[: b.new].std() + 1e-9)


def distance_score(z: np.ndarray) -> np.ndarray:
    """All the numbers together: the typical size of their distances from new."""
    return np.sqrt(np.mean(np.clip(z, -10, 10) ** 2, 1))


def smooth(score: np.ndarray) -> np.ndarray:
    """The middle of the last five recordings."""
    return pd.Series(score).rolling(SMOOTH, min_periods=1).median().to_numpy()


def alarm(score: np.ndarray, limit: float, new: int) -> int | None:
    """The first recording at which the alarm sounds, or None. Never in the commissioning window."""
    over = smooth(score) > limit
    over[:new] = False
    runs = np.convolve(over, np.ones(IN_A_ROW, int))[: len(over)]
    hit = np.flatnonzero(runs == IN_A_ROW)
    return int(hit[0]) if len(hit) else None


def verdict(at: int | None, length: int, enough: int = 10) -> str:
    """Early: under half the part's life used. Late: fewer than ten recordings left, or no alarm at all."""
    if at is None or length - at < enough:
        return "late"
    return "early" if at < length / 2 else "useful"
