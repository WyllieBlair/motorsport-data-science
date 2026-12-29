"""Look for the car ahead in the camera frames.

Covers every frame where GPS puts the car in view within 150 m, and a sample of
frames where it is not in view, to count false alarms. GPS picks the frames
only: the detector never sees it.

Usage: python detect.py path/to/efficientdet_lite2.tflite

Add a name for the results and a list of zooms to try a faster setting, such as
`python detect.py path/to/efficientdet_lite0.tflite lite0 3,4,5`.
"""

import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from geometry import DATA, load_truth
from racelab.vision import ZOOMS, anchors, decode, follow

VEHICLES = [2, 3, 5, 7]  # car, motorcycle, bus, truck
BAND = (150, 614)  # rows of the frame that hold the track ahead
EMPTY_RUNS, EMPTY_RUN = 20, 30  # runs of frames without a car in view, and their length
NEW_PASS = 3.0  # seconds without the car in view that start a new pass
WORKERS = 4


def network(path: str, threads: int = 1):
    from ai_edge_litert.interpreter import Interpreter

    net = Interpreter(path, num_threads=threads)
    net.allocate_tensors()
    given = net.get_input_details()[0]["index"]
    size = net.get_input_details()[0]["shape"][1]
    scores, boxes = (o["index"] for o in sorted(net.get_output_details(), key=lambda o: -o["shape"][-1]))
    base = anchors(size)

    def best_box(crop: np.ndarray) -> np.ndarray:
        """Score and box, in crop pixels, of the most car-like thing in a square crop."""
        pixels = cv2.cvtColor(cv2.resize(crop, (size, size)), cv2.COLOR_BGR2RGB).astype(np.float32)
        net.set_tensor(given, ((pixels - 127) / 128)[None])
        net.invoke()
        score = net.get_tensor(scores)[0][:, VEHICLES].max(axis=1)
        best = int(score.argmax())
        box = decode(net.get_tensor(boxes)[0][best:best + 1], base[best:best + 1])[0]
        return np.array([score[best], *(box * crop.shape[0] / size)])

    return best_box


def run(job: tuple[str, pd.DataFrame, tuple[float, ...]]) -> pd.DataFrame:
    """Follow the car through one unbroken run of frames."""
    path, rows, zooms = job
    frames = (cv2.imread(str(DATA / "frames" / f"{stamp}.jpg")) for stamp in rows["Stamp"])
    found = [[*hit, good] for hit, good in follow(rows["Time"], frames, BAND, network(path), zooms)]
    return rows.assign(**dict(zip(["Score", "Left", "Top", "Right", "Bottom", "Found"], zip(*found))))


def main() -> None:
    truth = load_truth()
    seen = truth[truth["InView"]]
    runs = [rows for _, rows in seen.groupby((seen["Time"].diff() > NEW_PASS).cumsum())]
    empty = truth[truth["OutOfView"]]
    starts = np.linspace(0, len(empty) - EMPTY_RUN, EMPTY_RUNS).astype(int)
    blocks = [empty.iloc[i:i + EMPTY_RUN] for i in starts]
    name = f"detections-{sys.argv[2]}.csv" if len(sys.argv) > 2 else "detections.csv"
    zooms = tuple(map(float, sys.argv[3].split(","))) if len(sys.argv) > 3 else ZOOMS
    jobs = [(sys.argv[1], rows, zooms) for rows in sorted(runs + blocks, key=len, reverse=True)]
    with ProcessPoolExecutor(WORKERS) as pool:
        table = pd.concat(pool.map(run, jobs)).sort_values("Stamp")
    table.round(3).to_csv(Path(__file__).parent / "results" / name, index=False)
    print("Milliseconds a frame:", round(speed(sys.argv[1], zooms)))
    print(len(seen), "frames with the car,", sum(map(len, blocks)), "without")


def speed(path: str, zooms: tuple[float, ...], threads: int = 4, frames: int = 40) -> float:
    """Typical milliseconds to follow the car through one frame, on one process, without reading the file."""
    rows = load_truth().query("InView and Ahead < 80").iloc[:frames]
    images = [cv2.imread(str(DATA / "frames" / f"{stamp}.jpg")) for stamp in rows["Stamp"]]
    start, took = time.perf_counter(), []
    for _ in follow(rows["Time"], images, BAND, network(path, threads), zooms):
        took.append(time.perf_counter() - start)
        start = time.perf_counter()
    return 1000 * float(np.median(took))


if __name__ == "__main__":
    main()
