"""Colour the ground round the track, and find its barriers, in the same laser survey as survey.py.

The survey plane carried a camera, so every point has the colour it had in 2017. The low points, averaged on to a grid of
half a metre, show what the ground is made of: grass, tarmac, concrete or painted run-off. The camera's colours are pale and
run into each other at every edge, so each kind of ground gets one colour from Formula 1's photos of the 2024 to 2026 races.
Barriers are walls and rails thinner than a metre that stand up from the ground on both sides and run on for at least 25 m.

Writes docs/race-engineer/ground.webp, docs/race-engineer/barriers.json and results/ground.json.
Usage: pip install numpy scipy pillow laspy[lazrs], then python ground.py
"""

import json

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.signal import fftconvolve

from survey import BLUE, GROUND, HERE, NEAR, OTHER, PAGE, RED, REST, STEP, Lap, Z, KIND, inside, land, middle, n, outline, points, tidy

CELL = 0.5  # metres
LEFT, BOTTOM, WIDE, HIGH = -337, -634, 1576, 2340  # the picture's corner in circuit axes, and its size in cells
LAND = (0x8B, 0x91, 0x92)  # the model's own grey, which the picture fades into where nothing was read
LONG, TURN = 21, 7.5  # cells: length of the piece of line looked for; degrees between the directions tried
# What the ground is made of, and its colour in daylight in the photos. The run-off inside turn 2 was teal and green in 2017 and is dark blue now.
TONES = {"grass": (0.34, 0.4, 0.19), "tarmac": (0.44, 0.44, 0.45), "concrete": (0.66, 0.65, 0.62), "green": (0.25, 0.62, 0.46), "dark green": (0.2, 0.38, 0.35), "blue": (0.19, 0.26, 0.37)}
TURN_2 = (520, 720, 2110, 2330)  # cells from the left and the top: a box round that run-off
TALL = (0.4, 2.6)  # metres: how high a barrier may be


def grid(p: np.ndarray, values: np.ndarray | None = None) -> np.ndarray:
    k = ((p[:, 1] - BOTTOM) / CELL).astype(int) * WIDE + ((p[:, 0] - LEFT) / CELL).astype(int)
    return np.bincount(k, values, WIDE * HIGH).reshape(HIGH, WIDE)


def picture(low: np.ndarray) -> np.ndarray:
    """Average colour of each square, holes filled from wider and wider circles round them, fading to the model's grey further out."""
    count, colour = grid(low).astype(float), [grid(low, low[:, c] / 65535) for c in range(RED, BLUE + 1)]
    out, missing = np.zeros((HIGH, WIDE, 3)), np.ones((HIGH, WIDE))
    for wide in (0.6, 3, 12, 50, 200):  # squares with no points take the average of an ever wider circle round them
        weight = ndimage.gaussian_filter(count, wide, truncate=3)
        use = missing * np.clip(weight / 0.2, 0, 1)
        out += np.dstack([ndimage.gaussian_filter(c, wide, truncate=3) for c in colour]) / np.maximum(weight, 1e-6)[..., None] * use[..., None]
        missing -= use
    filled = out + np.array(LAND) / 255 * missing[..., None]
    fade = np.clip((ndimage.distance_transform_edt(~ndimage.binary_closing(count > 0, iterations=8)) * CELL - 5) / 60, 0, 1)[..., None]
    return filled * (1 - fade) + np.array(LAND) / 255 * fade


def lines(p: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """How much each square looks like part of a thin wall, the wall's direction there, and its height."""
    k = ((p[:, 1] - BOTTOM) / CELL).astype(int), ((p[:, 0] - LEFT) / CELL).astype(int)
    top, floor = np.full((HIGH, WIDE), -np.inf), np.full((HIGH, WIDE), np.inf)
    np.maximum.at(top, k, p[:, Z])
    np.minimum.at(floor, k, p[:, Z])
    seen = np.isfinite(floor)
    near = ndimage.distance_transform_edt(~seen, return_distances=False, return_indices=True)
    top, floor = top[tuple(near)], floor[tuple(near)]
    rise = np.full(top.shape, -np.inf)
    for dx, dy in ((4, 0), (0, 4), (3, 3), (3, -3)):  # above the ground 2 m away on both sides, so a bank is not a wall
        rise = np.maximum(rise, top - np.maximum(np.roll(floor, (dy, dx), (0, 1)), np.roll(floor, (-dy, -dx), (0, 1))))
    sure = ndimage.binary_erosion(ndimage.binary_closing(seen, np.ones((5, 5))), np.ones((9, 9)))
    thin = ((rise > TALL[0]) & (rise < TALL[1]) & sure).astype(float)
    fat, size = ndimage.maximum_filter(thin, 2), LONG + 12
    best, way = np.zeros(thin.shape), np.zeros(thin.shape)
    for angle in np.radians(np.arange(0, 180, TURN)):
        def along(aside: float) -> np.ndarray:
            k, m = np.zeros((size, size)), (size - 1) / 2
            for t in np.linspace(-LONG / 2, LONG / 2, 2 * LONG):
                k[round(m + np.sin(angle) * t + np.cos(angle) * aside), round(m + np.cos(angle) * t - np.sin(angle) * aside)] = 1
            return fftconvolve(fat, (k / k.sum())[::-1, ::-1], "same")
        score = along(0) - 0.8 * np.maximum(along(4), along(-4))  # bushes and roofs are as busy beside the line as on it
        way[score > best] = angle
        best = np.maximum(best, score)
    return best, way, np.where(thin > 0, rise, np.nan)


def follow(best: np.ndarray, way: np.ndarray, rise: np.ndarray, start: float = 0.72, stop: float = 0.42) -> list[np.ndarray]:
    """Walk along each line in steps of 1.5 m, from its clearest square outwards, until it fades. Returns x, y and height."""
    left, found = best.copy(), []
    level = lambda q: ndimage.map_coordinates(best, [[q[1]], [q[0]]], order=1)[0]
    for k in np.argsort(best, axis=None)[::-1]:
        y, x = divmod(int(k), WIDE)
        if best[y, x] < start:
            break
        if left[y, x] <= 0:
            continue
        sides = []
        for turn in (0, np.pi):
            spot, angle, walk, weak = np.array([x, y], float), way[y, x] + turn, [], 0
            while weak < 4 and len(walk) < 2000:
                tries = [(level(q := spot + 3 * np.array([np.cos(a), np.sin(a)])) - 0.25 * abs(a - angle), a, q) for a in angle + np.radians(np.arange(-16, 17, 4))]
                _, angle, spot = max(tries, key=lambda t: t[0])
                if not (2 < spot[0] < WIDE - 3 and 2 < spot[1] < HIGH - 3) or left[int(spot[1]), int(spot[0])] < 0:
                    break
                weak = weak + 1 if level(spot) < stop else 0
                walk.append(spot)
            sides.append(walk[: len(walk) - weak] if weak else walk)
        path = np.array([*sides[1][::-1], [x, y], *sides[0]], float)
        for px, py in path:
            a, b = int(py), int(px)
            left[max(a - 4, 0) : a + 5, max(b - 4, 0) : b + 5] = -1
        if len(path) * 1.5 < 25:
            continue
        tall = np.array([np.nanmedian(w) if np.isfinite(w := rise[int(b) - 3 : int(b) + 4, int(a) - 3 : int(a) + 4]).any() else np.nan for a, b in path])
        if np.isnan(tall).mean() > 0.35:
            continue
        tall = np.where(np.isnan(tall), np.nanmedian(tall), tall)
        found.append(np.column_stack([ndimage.gaussian_filter1d((path[:, 0] + 0.5) * CELL + LEFT, 1, mode="nearest"), ndimage.gaussian_filter1d((path[:, 1] + 0.5) * CELL + BOTTOM, 1, mode="nearest"), ndimage.median_filter(tall, 9, mode="nearest")]))
    return found


def lightness(colour: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """CIE Lab: how light a colour is, how red rather than green, and how yellow rather than blue."""
    linear = np.where(colour <= 0.04045, colour / 12.92, ((colour + 0.055) / 1.055) ** 2.4)
    x, y, z = np.moveaxis(linear @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]) / [0.9505, 1, 1.089], -1, 0)
    x, y, z = (np.where(v > 0.008856, np.cbrt(v), 7.787 * v + 16 / 116) for v in (x, y, z))
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)


def painted(seen: np.ndarray) -> tuple[np.ndarray, dict]:
    """The same ground in clean colours: each square takes the kind most of its neighbours are. `seen` has north at the top."""
    light, red, yellow = lightness(ndimage.gaussian_filter(seen, (1, 1, 0)))
    away = np.abs(seen - np.array(LAND) / 255).max(-1)  # nothing where the survey read nothing
    green, grass = red < -13, (yellow > 4) & (red >= -13)
    dark = (red < -4.5) & ~green & (yellow < -2)
    concrete = (light > 72) & (red > -10) & ~grass
    kinds = np.stack([grass, ~(grass | concrete | green | dark), concrete, green, dark])
    sure = (light > 36) & (away > 0.004)  # shadows say nothing about what lies in them
    near, wide = (np.stack([ndimage.gaussian_filter((k & sure).astype(float), size) for k in kinds]) for size in (2.2, 12))
    kind = np.where(near.sum(0) > 0.05, near.argmax(0), wide.argmax(0))
    for which in range(len(kinds)):  # patches under 60 square metres are mostly shadows and roofs, so they take what lies round them
        spots, count = ndimage.label(kind == which)
        small = np.isin(spots, 1 + np.flatnonzero(ndimage.sum_labels(np.ones_like(spots), spots, np.arange(1, count + 1)) * CELL**2 < 60))
        nearest = ndimage.distance_transform_edt(small, return_distances=False, return_indices=True)
        kind = kind[tuple(nearest)]
    left, right, top, low = TURN_2
    box = kind[top:low, left:right]
    (patches, _), (spots, _) = ndimage.label(box == 3), ndimage.label(box >= 3)
    box[spots == spots[patches == np.bincount(patches[patches > 0]).argmax()][0]] = 5  # the paint joined to the largest green patch
    shades = ndimage.gaussian_filter(light, 2) - ndimage.gaussian_filter(light, 40)
    out = np.array(list(TONES.values()))[kind] * (1 + np.clip(0.009 * shades, -0.15, 0.15))[..., None]  # lighter and darker places stay so
    known = np.clip(ndimage.gaussian_filter(away, 10) / 0.1, 0, 1)[..., None]
    share = {name: round(float((kind[known[..., 0] > 0.5] == i).mean()), 3) for i, name in enumerate(TONES)}
    return ndimage.gaussian_filter(out, (0.7, 0.7, 0)) * known + np.array(LAND) / 255 * (1 - known), share


def simpler(path: np.ndarray, most: float = 0.12) -> np.ndarray:
    """Leaves out points that lie within `most` metres of the straight line between the ones kept."""
    a, b = path[0], path[-1]
    gap = b[:2] - a[:2]
    off = np.abs((path[:, 0] - a[0]) * gap[1] - (path[:, 1] - a[1]) * gap[0]) / max(np.hypot(*gap), 1e-6) + 0.3 * np.abs(path[:, 2] - np.linspace(a[2], b[2], len(path)))
    k = int(off.argmax())
    return np.array([a, b]) if off[k] <= most or len(path) < 3 else np.vstack([simpler(path[: k + 1], most)[:-1], simpler(path[k:], most)])


def make(p: np.ndarray) -> None:
    p = p[(p[:, 0] > LEFT) & (p[:, 0] < LEFT + WIDE * CELL) & (p[:, 1] > BOTTOM) & (p[:, 1] < BOTTOM + HIGH * CELL)]
    low = p[np.isin(p[:, KIND], (GROUND, OTHER, REST))]
    survey = json.loads((PAGE / "survey.json").read_text())
    lap = Lap(middle + np.array(survey["shift"]).reshape(-1, 2) / 100)
    edges = np.column_stack([survey["right"], survey["left"]]) / 10
    clean, share = painted(np.clip(picture(low), 0, 1)[::-1])
    Image.fromarray((np.clip(clean, 0, 1) * 255).astype("u1")).save(PAGE / "ground.webp", quality=75, method=6)

    place, left = lap.find(low[:, :2])
    k = np.round(place).astype(int) % n
    stripes, shape = [], []
    colour = low[:, RED : BLUE + 1] / 65535
    for side, a, b, wide in survey["kerbs"]:
        s, e = (1, 1) if side == "left" else (-1, 0)
        out, here = s * (left - edges[k, e]), (place > a + 1) & (place < b - 1)
        on = here & (out > 0.35) & (out < 0.95)
        slot = ((place[on] - a) * STEP / 0.25).astype(int)
        tone = np.array([np.median(colour[on][slot == q], axis=0) if (slot == q).sum() > 2 else [np.nan] * 3 for q in range(slot.max() + 1)])
        stripes.append(tone)
        road = here & (out > -1.5) & (out < -0.2)
        for o in np.arange(-0.4, 2.8, 0.2):
            ring = here & (out >= o) & (out < o + 0.2)
            if ring.sum() > 20 and o < wide / 10:
                lean = np.array(survey["bank"])[k] / 1000
                level = low[:, Z] - lean * left
                near = np.array([np.median(level[road][np.abs(place[road] - q) < 0.6]) if (np.abs(place[road] - q) < 0.6).any() else np.nan for q in np.arange(np.ceil(a), b)])
                got = [np.median(level[ring][np.abs(place[ring] - q) < 0.6]) - v for q, v in zip(np.arange(np.ceil(a), b), near) if (np.abs(place[ring] - q) < 0.6).any()]
                shape.append([o + 0.1, np.nanmedian(got)])
    tone = np.vstack(stripes)
    tone = tone[np.isfinite(tone[:, 0])]
    tint = (tone[:, :2].mean(1) - tone[:, 2]) / tone[:, :2].mean(1)
    best = []  # the length of one pair of stripes that explains the colours of each kerb best
    for t in stripes:
        v = (t[:, :2].mean(1) - t[:, 2]) / t[:, :2].mean(1)
        x = np.arange(len(v)) * 0.25
        good = np.isfinite(v)
        v = v - np.nanmean(v)
        power = [(abs((v[good] * np.exp(2j * np.pi * x[good] / L)).mean()), L) for L in np.arange(1, 8, 0.05)]
        best.append(max(power)[1])
    shape = np.array(shape)
    profile = [[float(o), float(np.median(shape[np.isclose(shape[:, 0], o), 1]))] for o in np.unique(shape[:, 0].round(3)) if np.isclose(shape[:, 0], o).sum() > 3]

    walls, houses = [], [outline(b) for b in land["close"]]
    houses = [r.mean(axis=0) + (r - r.mean(axis=0)) * 1.15 for r in houses]
    for w in follow(*lines(p)):
        at, aside = lap.find(w[:, :2])
        i = np.round(at).astype(int) % n
        out = np.maximum(aside - edges[i, 1], edges[i, 0] - aside)
        housed = np.any([inside(r, w[:, :2]) for r in houses], axis=0)
        if np.median(out) < 1.5 or np.percentile(out, 10) > 32 or housed.mean() > 0.3 or (len(w) < 30 and np.median(out) > 20):
            continue
        for run in np.split(np.arange(len(w)), np.flatnonzero(np.diff((out > 1).astype(int))) + 1):  # a bridge over the road is not a barrier across it
            if out[run[0]] > 1 and len(run) > 8:
                walls.append(simpler(w[run]))
    length = float(sum(np.hypot(*np.diff(w[:, :2], axis=0).T).sum() for w in walls))
    page = {"credit": survey["credit"], "note": "Each barrier is x, y and height in decimetres, in circuit.json's axes, one point after another. From ground.py.",
            "picture": [LEFT, BOTTOM, WIDE * CELL, HIGH * CELL], "barriers": [np.round(10 * w).astype(int).ravel().tolist() for w in walls]}
    (PAGE / "barriers.json").write_text(json.dumps(page, separators=(",", ":")) + "\n")
    report = {"cell_m": CELL, "ground_share": share, "barriers": len(walls), "barrier_length_m": length, "barrier_height_m_10_50_90": np.percentile(np.concatenate([w[:, 2] for w in walls]), [10, 50, 90]),
              "kerb_colours": {"yellow": np.median(tone[tint > np.percentile(tint, 80)], axis=0), "green": np.median(tone[tint < np.percentile(tint, 20)], axis=0)}, "kerb_stripe_pair_m": best, "kerb_rise_m": profile}
    (HERE / "results" / "ground.json").write_text(json.dumps(tidy(report), indent=1) + "\n")
    print(json.dumps(tidy(report), indent=1))


if __name__ == "__main__":
    make(points(Lap(middle).spots[::4]))
