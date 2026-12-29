"""Finding a car in a video frame and turning its size and place into metres.

The network is EfficientDet-Lite2, trained by Google on everyday photographs.
It has not been trained on racing cars.
"""

import numpy as np

SIZE = 448  # pixels the network looks at
ANCHOR_SCALE = 3.0
WINDOW, LEAST = 2.0, 5  # seconds of measurements behind each distance, and how many it needs

STEP = 400  # pixels between scanning windows
ZOOM = 2.5  # a closer look covers this many times the size of the box
START, KEEP = 0.35, 0.20  # score needed to pick up a car, and to keep following it
LOST = 0.7  # seconds without a match before searching the whole frame again
JUMP = 1.4  # a followed car cannot change size by more than this factor between matches
SHAPE = (1.3, 3.5)  # width over height of a racing car seen from behind


def anchors(size: int = SIZE) -> np.ndarray:
    """The network's starting boxes as centre y, centre x, height, width."""
    out = []
    for level in range(3, 8):
        stride = 2**level
        centre = (np.arange(int(np.ceil(size / stride))) + 0.5) * stride
        shapes = [(ANCHOR_SCALE * stride * 2 ** (octave / 3) / np.sqrt(ratio),
                   ANCHOR_SCALE * stride * 2 ** (octave / 3) * np.sqrt(ratio))
                  for octave in range(3) for ratio in (1, 2, 0.5)]
        y, x = (np.repeat(v.ravel(), len(shapes)) for v in np.meshgrid(centre, centre, indexing="ij"))
        out.append(np.column_stack([y, x, np.tile(shapes, (len(centre) ** 2, 1))]))
    return np.concatenate(out)


def decode(offsets: np.ndarray, base: np.ndarray) -> np.ndarray:
    """Network output to boxes: left, top, right, bottom."""
    y = offsets[:, 0] * base[:, 2] + base[:, 0]
    x = offsets[:, 1] * base[:, 3] + base[:, 1]
    h, w = np.exp(offsets[:, 2]) * base[:, 2], np.exp(offsets[:, 3]) * base[:, 3]
    return np.column_stack([x - w / 2, y - h / 2, x + w / 2, y + h / 2])


def undistort(u, v, camera: dict) -> tuple[np.ndarray, np.ndarray]:
    """Pixels to straight-line directions: x to the right and y down, at one metre."""
    xd, yd = (np.asarray(u) - camera["cx"]) / camera["fx"], (np.asarray(v) - camera["cy"]) / camera["fy"]
    k1, k2, p1, p2 = camera["distortion"]
    x, y = xd, yd
    for _ in range(10):
        r2 = x**2 + y**2
        bend = 1 + k1 * r2 + k2 * r2**2
        x = (xd - 2 * p1 * x * y - p2 * (r2 + 2 * x**2)) / bend
        y = (yd - p1 * (r2 + 2 * y**2) - 2 * p2 * x * y) / bend
    return x, y


def smooth(times, values, window: float = WINDOW, least: int = LEAST) -> np.ndarray:
    """Straight line through the last few seconds of measurements, read off at the latest.

    The line's slope is the median of the slopes between every pair, so a few wild
    values do not move it. Blank until there are enough measurements. Uses no later ones.
    """
    times, values = np.asarray(times, dtype=float), np.asarray(values, dtype=float)
    out = np.full(len(times), np.nan)
    for i, now in enumerate(times):
        near = (times > now - window) & (times <= now)
        if near.sum() < least:
            continue
        t, v = times[near] - now, values[near]
        a, b = np.triu_indices(len(t), 1)
        slope = np.median((v[b] - v[a]) / (t[b] - t[a]))
        out[i] = np.median(v - slope * t)
    return out


def look_near(frame: np.ndarray, box: np.ndarray, best_box) -> np.ndarray:
    """Score and box of the best match in a square around an earlier box."""
    side = int(np.clip(ZOOM * max(box[2] - box[0], box[3] - box[1]), 96, frame.shape[0]))
    left = int(np.clip((box[0] + box[2] - side) / 2, 0, frame.shape[1] - side))
    top = int(np.clip((box[1] + box[3] - side) / 2, 0, frame.shape[0] - side))
    return best_box(frame[top:top + side, left:left + side]) + [0, left, top, left, top]


def scan(frame: np.ndarray, band: tuple[int, int], best_box) -> np.ndarray:
    """Search the band of the frame that holds the track, then look closer at the best match."""
    side = band[1] - band[0]
    found = [best_box(frame[band[0]:band[1], left:left + side]) + [0, left, band[0], left, band[0]]
             for left in range(0, frame.shape[1] - side + 1, STEP)]
    return look_near(frame, max(found, key=lambda hit: hit[0])[1:], best_box)


def follow(times, frames, band: tuple[int, int], best_box):
    """Yield score, box and whether it counts as the car, for each frame in turn.

    Uses only the frames so far, so it could run live.
    """
    last, seen = None, -np.inf
    for time, frame in zip(times, frames):
        following = last is not None and time - seen <= LOST
        hit = look_near(frame, last, best_box) if following else scan(frame, band, best_box)
        wide, high = hit[3] - hit[1], hit[4] - hit[2]
        good = hit[0] > (KEEP if following else START) and SHAPE[0] < wide / high < SHAPE[1]
        if good and following:
            good = 1 / JUMP < high / (last[3] - last[1]) < JUMP
        if good:
            last, seen = hit[1:], time
        yield hit, good
