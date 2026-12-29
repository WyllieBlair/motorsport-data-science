"""Where GPS says the car ahead is, as seen from the camera."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).parents[2] / "data" / "racecar"
FORWARD, LEFT = 2.235, 0.121  # metres from the camera car's reference point to the camera
FAR = 150  # metres
HALF_VIEW = 0.27  # sideways metres per metre ahead that fit in the frame


def load_truth() -> pd.DataFrame:
    """One row per frame. Ahead and Side are in metres from the camera, Side to the left."""
    stamps = np.array(sorted(int(p.stem) for p in (DATA / "frames").glob("*.jpg")))
    me, other = (pd.read_csv(DATA / f"{name}.csv") for name in ("camera_car", "car_ahead"))
    start = stamps[0]
    at = (stamps - start) / 1e9

    def track(table, column, unwrap=False):
        values = np.unwrap(table[column]) if unwrap else table[column]
        return np.interp(at, (table["stamp"] - start) / 1e9, values)

    yaw = track(me, "yaw", unwrap=True)
    dx, dy = track(other, "x") - track(me, "x"), track(other, "y") - track(me, "y")
    ahead = dx * np.cos(yaw) + dy * np.sin(yaw) - FORWARD
    side = -dx * np.sin(yaw) + dy * np.cos(yaw) - LEFT
    inside = (ahead > 5) & (np.abs(side) < HALF_VIEW * ahead)
    return pd.DataFrame({
        "Stamp": stamps, "Time": at, "Ahead": ahead, "Side": side, "Speed": track(me, "speed"),
        "X": track(me, "x"), "Y": track(me, "y"), "Yaw": yaw, "OtherX": track(other, "x"), "OtherY": track(other, "y"),
        "OtherYaw": track(other, "yaw", unwrap=True),
        "InView": inside & (ahead < FAR),
        # Well clear of the edges, and nobody ahead at any distance.
        "OutOfView": (ahead < 0) | (np.abs(side) > 1.5 * HALF_VIEW * np.abs(ahead)),
    })


def load_camera() -> dict:
    return json.loads((DATA / "camera.json").read_text())
