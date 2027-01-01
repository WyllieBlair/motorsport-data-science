"""Measure Interlagos from the air: how the road tilts, how high it lies, its trees, kerbs and buildings.

Source: the city of Sao Paulo's laser survey of 2017, 32 billion points with colour,
https://registry.opendata.aws/pmsp-lidar/ (GPL 3). Only the thousand or so small tiles
near the track and the buildings of unknown height are read. The circuit file's outline is up to 6 m to one side in places, so the edges of
the road are first found in the survey itself and the circuit is bent on to them.

Writes docs/race-engineer/survey.json and results/survey.json. Downloads are kept in
data/lidar (not in the repository, 320 MB). Takes about a minute and a half, and one more the first time.

Usage: pip install numpy scipy laspy[lazrs], then python survey.py
"""

import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import laspy
import numpy as np
from scipy import ndimage, sparse
from scipy.interpolate import CubicSpline
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree

HERE = Path(__file__).parent
CACHE = HERE / "data" / "lidar"
PAGE = HERE.parents[1] / "docs" / "race-engineer"
SOURCE = "https://ept-m3dc-pmsp.s3.sa-east-1.amazonaws.com/"
# Circuit axes to the survey's own (EPSG:31983), from where land.py put the circuit on OpenStreetMap. Improved below.
SIZE, TURN, SLIDE = 0.9999753, 0.0000738, 326892.018 + 7377816.600j
NEAR = 62  # metres either side of the track that are read
ASSUMED = 50  # decimetres: what land.json gives a building without a height
SEED = 38
CROWN = 2.0  # half metres of smoothing before treetops are counted: less finds branches, more joins trees
X, Y, Z, KIND, SHINE, RED, GREEN, BLUE, TIME = range(9)  # columns of the points
GROUND, TREE, HOUSE, OTHER, REST = 2, 5, 6, 19, 20  # the survey's classes

# What others say about the tilt of each corner, as read on their pages, and the tilt here that answers it: first and last place.
DESCRIBED = [
    ["Turn 1 is banked heavily towards the inside", "https://tracinginsights.substack.com/p/2022-sao-paulo-grand-prix-preview", 60, 72, "banked"],
    ["the off-camber Turn 1", "https://f1blast.com/which-f1-tracks-have-the-biggest-elevation-changes/", 60, 72, "falls away"],
    ["the banked Descida do Lago turn", "https://f1blast.com/which-f1-tracks-have-the-biggest-elevation-changes/", 280, 290, "banked"],
    ["the negative camber found in Turn 4 (about a video game)", "https://realsport101.com/article/f1-2019-game-brazilian-grand-prix-track-guide", 280, 290, "falls away"],
    ["Pinheirinho: off-camber, low-speed patience corner", "https://f1da.beehiiv.com/p/brazil-grand-prix-sector-breakdown-and-analysis", 486, 500, "falls away"],
    ["the final banked corner", "https://www.astonmartinf1.com/api/races/2021-brazilian-gp", 800, 815, "banked"],
    ["the banked turn-14 Subida dos Boxes", "https://sportskeeda.com/f1/track-check-interlagos-autodromo-jose-carlos-pace-sao-paulo-brazil", 728, 742, "banked"],
]

circuit = json.loads((PAGE / "circuit.json").read_text())
land = json.loads((PAGE / "land.json").read_text())
middle, low, high, line = (np.array(circuit[k]) for k in ("middle", "low", "high", "line"))
n, STEP = len(middle), circuit["step"]
rng = np.random.default_rng(SEED)


# --- Reading the survey ----------------------------------------------------------------------------------------

def fetch(path: str) -> bytes:
    kept = CACHE / path.replace("/", "_")
    if not kept.exists():
        with urllib.request.urlopen(SOURCE + path, timeout=90) as answer:
            kept.write_bytes(answer.read())
    return kept.read_bytes()


def outline(b: list[int]) -> np.ndarray:
    """Corners of a building in land.json, in metres."""
    if len(b) == 6:
        c, s = np.cos(np.radians(b[5])), np.sin(np.radians(b[5]))
        return np.array([[b[1] + i * b[3] * c - j * b[4] * s, b[2] + i * b[3] * s + j * b[4] * c]
                         for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]) / 10
    return np.cumsum(np.array(b[1:]).reshape(-1, 2), axis=0) / 10


def points(wanted: np.ndarray) -> np.ndarray:
    """Every survey point near any of these places, in circuit axes."""
    bounds = json.loads(fetch("ept.json"))["bounds"]
    grow = SIZE * np.exp(1j * TURN)
    there = (wanted @ [1, 1j]) * grow + SLIDE
    there = np.column_stack([there.real, there.imag])

    def near(key: str) -> bool:
        depth, i, j, _ = map(int, key.split("-"))
        side = (bounds[3] - bounds[0]) / 2**depth
        corner = np.array([bounds[0] + i * side, bounds[1] + j * side])
        return bool((np.hypot(*(np.clip(there, corner, corner + side) - there).T) < NEAR).any())

    tiles, todo = [], ["0-0-0-0"]
    while todo:
        for key, count in json.loads(fetch(f"ept-hierarchy/{todo.pop()}.json")).items():
            if count and near(key):
                todo.append(key) if count == -1 else tiles.append(key)
    with ThreadPoolExecutor(12) as pool:
        list(pool.map(lambda key: fetch(f"ept-data/{key}.laz"), tiles))

    tree = cKDTree(wanted)

    def read(key: str) -> np.ndarray:
        t = laspy.read(CACHE / f"ept-data_{key}.laz")
        here = (np.asarray(t.x) + 1j * np.asarray(t.y) - SLIDE) / grow
        keep = tree.query(np.column_stack([here.real, here.imag]))[0] < NEAR
        here = here[keep]
        return np.column_stack([here.real, here.imag] + [np.asarray(t[k])[keep] for k in ("z", "classification", "intensity", "red", "green", "blue", "gps_time")])

    with ThreadPoolExecutor(4) as pool:
        return np.vstack(list(pool.map(read, sorted(tiles))))


# --- Laying the circuit on the survey --------------------------------------------------------------------------

class Lap:
    """Turns map positions into a place along the lap and metres to the left of its middle line, and back."""

    def __init__(self, middle: np.ndarray):
        self.curve = CubicSpline(np.arange(n + 1), np.vstack([middle, middle[:1]]), bc_type="periodic")
        self.fine = np.arange(0, n, 0.05)
        self.spots, self.ahead = self.curve(self.fine), self.unit(self.fine)
        self.tree = cKDTree(self.spots)

    def unit(self, place: np.ndarray) -> np.ndarray:
        ahead = self.curve(place, 1)
        return ahead / np.hypot(*ahead.T)[:, None]

    def find(self, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        _, i = self.tree.query(xy, workers=4)
        gap, ahead = xy - self.spots[i], self.ahead[i]
        return (self.fine[i] + (gap * ahead).sum(1) / STEP) % n, ahead[:, 0] * gap[:, 1] - ahead[:, 1] * gap[:, 0]

    def beside(self, place: np.ndarray, left: np.ndarray) -> np.ndarray:
        ahead = self.unit(place)
        return self.curve(place) + np.column_stack([-ahead[:, 1], ahead[:, 0]]) * np.asarray(left)[:, None]


BIN, HALF = 0.2, 20  # metres: width of a square across the road, and how far out is looked at


def find_edges(p: np.ndarray, place: np.ndarray, left: np.ndarray, reach: float) -> np.ndarray:
    """Right and left edge of the tarmac at each place.

    Tarmac sends little of the laser back (under 30, grass and kerbs over 40), and a white line runs along its edge.
    The best pair of edges is found for the whole lap at once, where moving sideways between places costs something.
    """
    wide = int(2 * HALF / BIN)
    use = np.abs(left) < HALF
    cell = np.round(place[use]).astype(int) % n * wide + ((left[use] + HALF) / BIN).astype(int).clip(0, wide - 1)
    count = np.bincount(cell, minlength=n * wide).reshape(n, wide)

    def picture(values: np.ndarray) -> np.ndarray:
        total = np.bincount(cell, values[use], minlength=n * wide).reshape(n, wide)
        blur = [1, 2, 1]
        return ndimage.convolve1d(total, blur, axis=1) / np.maximum(ndimage.convolve1d(count.astype(float), blur, axis=1), 1)

    bright = picture(p[:, RED:BLUE + 1].mean(axis=1) / 65535)
    dark = 1 / (1 + np.exp((picture(p[:, SHINE]) - 28) / 4))

    def likely(way: int) -> np.ndarray:
        def box(image: np.ndarray, a: int, b: int) -> np.ndarray:
            return np.mean([np.roll(image, -way * k, axis=1) for k in range(a, b + 1)], axis=0)
        paint = np.clip(bright - box(bright, -4, -2) / 2 - box(bright, 2, 4) / 2, 0, 0.2) / 0.2
        return 1.2 * paint * box(dark, -6, -2) + (box(dark, -6, -1) - box(dark, 1, 3)).clip(0) + 0.8 * box(dark, -10, -2)

    shift, extra = np.meshgrid(np.arange(-reach, reach + 0.01, BIN), np.arange(-3, 3.01, BIN), indexing="ij")
    row = np.arange(n)[:, None, None]
    column = lambda metres: ((metres + HALF) / BIN).astype(int).clip(0, wide - 1)  # noqa: E731
    gain = (likely(1)[row, column(high[:, None, None] + shift + extra)] + likely(-1)[row, column(low[:, None, None] + shift - extra)]
            - 0.03 * np.abs(extra) - 0.01 * np.abs(shift))
    came, index, total = np.empty(gain.shape, int), np.arange(shift.size).reshape(shift.shape), np.zeros(shift.shape)
    span = [(a, b) for a in range(-3, 4) for b in range(-3, 4)]
    for turn in range(2):  # once round to warm up, so that the lap joins
        for i in range(n):
            choices = np.stack([ndimage.shift(total, (a, b), order=0, cval=-1e9) - 0.12 * np.hypot(a, b) for a, b in span])
            best = choices.argmax(axis=0)
            move = np.array(span)[best]
            came[i] = index[(np.arange(shift.shape[0])[:, None] - move[..., 0]).clip(0, shift.shape[0] - 1),
                            (np.arange(shift.shape[1])[None] - move[..., 1]).clip(0, shift.shape[1] - 1)]
            total = choices.max(axis=0) + gain[i]
            total -= total.max()
    path, k = np.empty(n, int), total.argmax()
    for i in range(n - 1, -1, -1):
        path[i], k = k, came[i].flat[k]
    return np.column_stack([low + shift.flat[path] - extra.flat[path], high + shift.flat[path] + extra.flat[path]])


def bend_to(lap: Lap, moved: np.ndarray, stiff: float = 30.0) -> np.ndarray:
    """A smooth sideways and lengthways shift for each place that explains how far its road lies to the left."""
    ahead = lap.unit(np.arange(n))
    across = sparse.hstack([sparse.diags(-ahead[:, 1]), sparse.diags(ahead[:, 0])]).tocsr()
    second = sparse.csr_matrix(np.roll(np.eye(n), 1, 0) + np.roll(np.eye(n), -1, 0) - 2 * np.eye(n))
    first = sparse.csr_matrix(np.roll(np.eye(n), -1, 0) - np.eye(n))
    smooth = sparse.block_diag([stiff * second.T @ second + 0.05 * first.T @ first] * 2)
    trust = np.ones(n)
    for _ in range(10):  # places where a pit road joins count less
        shift = spsolve((across.T @ sparse.diags(trust) @ across + smooth).tocsc(), across.T @ (trust * moved))
        trust = 1 / (1 + ((across @ shift - moved) / 0.5) ** 2)
    return shift.reshape(2, n).T


def align(p: np.ndarray) -> tuple[Lap, np.ndarray, np.ndarray, dict]:
    spots, report = middle.copy(), {}
    for name, reach in (("first", 6), ("second", 3), ("third", 3)):
        lap = Lap(spots)
        place, left = lap.find(p[:, :2])
        edges = find_edges(p, place, left, reach)
        moved = edges.mean(axis=1) - (low + high) / 2
        report[name] = {"middle_shift_m": np.median(np.abs(moved)), "shift_95_m": np.percentile(np.abs(moved), 95), "worst_shift_m": np.abs(moved).max()}
        if name != "third":
            spots = spots + bend_to(lap, moved)
    shift = spots - middle
    a, b = middle @ [1, 1j], spots @ [1, 1j]
    grow = np.sum((b - b.mean()) * (a - a.mean()).conj()) / np.sum(np.abs(a - a.mean()) ** 2)
    left_over = np.abs(b - b.mean() - grow * (a - a.mean()))
    report["circuit_to_survey"] = {"median_m": np.median(np.hypot(*shift.T)), "worst_m": np.hypot(*shift.T).max(), "best_turn_degrees": np.degrees(np.angle(grow)),
                                   "best_size": np.abs(grow), "left_after_turn_slide_and_size_median_m": np.median(left_over), "left_after_worst_m": left_over.max()}
    wide = np.diff(edges, axis=1)[:, 0]
    report["road_width_m"] = {"survey": wide.mean(), "circuit": (high - low).mean(), "difference_sd": (wide - high + low).std()}
    return lap, edges, shift, report


# --- The road --------------------------------------------------------------------------------------------------

def plane(left: np.ndarray, along: np.ndarray, height: np.ndarray, order: int = 1) -> tuple[np.ndarray, np.ndarray, float]:
    """Height = a + tilt * left + slope * along (+ hump * left^2), leaving out cars, people and bridges. Also how sure each is, and the scatter."""
    sheet = np.column_stack([np.ones(len(left)), left, along, *([left**2] if order > 1 else [])])
    keep = np.abs(height - np.percentile(height, 40)) < 1.5
    for _ in range(8):
        fit = np.linalg.lstsq(sheet[keep], height[keep], rcond=None)[0]
        gap = height - sheet @ fit
        keep = np.abs(gap - np.median(gap[keep])) < max(3 * 1.4826 * np.median(np.abs(gap[keep] - np.median(gap[keep]))), 0.03)
    noise = gap[keep].std()
    return fit, noise * np.sqrt(np.diag(np.linalg.inv(sheet[keep].T @ sheet[keep]))), noise


def on_road(p: np.ndarray, place: np.ndarray, left: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """Tarmac between the white lines. Where a pit road joins, no wider than the circuit file says, give or take."""
    right, far = np.maximum(edges[:, 0], low - 1.5), np.minimum(edges[:, 1], high + 1.5)
    i = np.round(place).astype(int) % n
    return (left > right[i] + 0.4) & (left < far[i] - 0.4) & (p[:, SHINE] < 36) & np.isin(p[:, KIND], (GROUND, OTHER, REST))


def measure_road(p: np.ndarray, place: np.ndarray, left: np.ndarray, centre: np.ndarray, half: float = 0.5, order: int = 1, least: int = 60) -> np.ndarray:
    """Tilt, its error, height in the middle, its error, scatter and hump at each place, from the points within `half` a place."""
    rank = np.argsort(place)
    p, place, left = p[rank], place[rank], left[rank]
    answer = np.full((n, 6), np.nan)
    wrapped = np.concatenate([place - n, place, place + n])
    for i in range(n):
        a, b = np.searchsorted(wrapped, [i - half, i + half])
        k = np.arange(a, b) % len(place)
        if len(k) < least or np.ptp(left[k]) < 5:
            continue
        fit, sure, noise = plane(left[k] - centre[i], (wrapped[a:b] - i) * STEP, p[k, Z], order)
        answer[i] = fit[1], sure[1], fit[0], sure[0], noise, fit[3] if order > 1 else 0
    return answer


def check_road(road: np.ndarray, p: np.ndarray, place: np.ndarray, left: np.ndarray, centre: np.ndarray) -> dict:
    half = rng.random(len(p)) < 0.5
    one, two = (measure_road(p[k], place[k], left[k], centre) for k in (half, ~half))
    starts = np.sort(p[:, TIME])
    starts = np.r_[starts[0], starts[1:][np.diff(starts) > 60]]  # the aircraft came over several times, minutes apart
    flight = np.searchsorted(starts, p[:, TIME], side="right")
    each = [measure_road(p[flight == f], place[flight == f], left[flight == f], centre) for f in range(1, len(starts) + 1)]
    pairs = [(a[:, 0] - b[:, 0], a[:, 2] - b[:, 2]) for i, a in enumerate(each) for b in each[:i]]
    tilt, tall = (np.concatenate([pair[k][np.isfinite(pair[k])] for pair in pairs]) for k in (0, 1))
    step = np.diff(np.r_[road[:, 0], road[0, 0]])
    humps = measure_road(p, place, left, centre, order=2)[:, 5]
    return {"points_used": len(p), "points_per_place": len(p) / n, "least_points_at_a_place": int(np.bincount(np.round(place).astype(int) % n).min()),
            "scatter_about_the_plane_m": np.median(road[:, 4]), "error_from_the_fit": np.median(road[:, 1]),
            "halves": {"typical_difference": np.median(np.abs(one[:, 0] - two[:, 0])), "sd": np.std(one[:, 0] - two[:, 0]), "correlation": np.corrcoef(one[:, 0], two[:, 0])[0, 1]},
            "flights": {"passes": len(starts), "comparisons": len(tilt), "typical_difference": np.median(np.abs(tilt)), "sd": tilt.std(), "height_sd_m": tall.std()},
            "neighbours": {"sd": step.std(), "largest": np.abs(step).max()},
            "range": [road[:, 0].min(), road[:, 0].max()], "sag_or_crown_typical_m_at_6_m_out": 36 * np.median(np.abs(humps))}


def corners(bank: np.ndarray, lap: Lap) -> list[dict]:
    spots = lap.curve(np.arange(n))
    out, back = np.roll(spots, -4, 0) - spots, spots - np.roll(spots, 4, 0)
    bend = np.arctan2(back[:, 0] * out[:, 1] - back[:, 1] * out[:, 0], (out * back).sum(1)) / (4 * STEP)
    found = []
    for turn in circuit["turns"]:
        near = np.arange(turn["at"] - 3, turn["at"] + 4) % n
        found.append({"name": turn["name"], "at": turn["at"], "way": "left" if bend[near].mean() > 0 else "right", "radius_m": 1 / abs(bend[near].mean()),
                      "tilt_into_the_bend_percent": -100 * np.sign(bend[near].mean()) * bank[near].mean()})
    tight = np.abs(bend) > 1 / 200
    return [*found, {"share_of_bends_tilted_the_helpful_way": float((bend * bank < 0)[tight].mean()), "places_tighter_than_200_m": int(tight.sum()),
                     "places_falling_away_over_1_percent": np.flatnonzero(tight & (-np.sign(bend) * bank < -0.01)).tolist()}]


def compare(bank: np.ndarray, turns: list[dict]) -> list[dict]:
    answers = []
    for words, page, first, last, says in DESCRIBED:
        way = min(turns[:-1], key=lambda t: abs(t["at"] - (first + last) / 2))["way"]
        tilt = 100 * bank[first:last + 1].mean() * (-1 if way == "left" else 1)
        answers.append({"words": words, "source": page, "tilt_into_the_bend_percent": tilt, "agrees": bool((tilt > 0) == (says == "banked"))})
    return answers


# --- Beside the road -------------------------------------------------------------------------------------------

def find_kerbs(p: np.ndarray, place: np.ndarray, left: np.ndarray, edges: np.ndarray) -> list[list]:
    """Painted kerbs: bright, and striped along the lap. Each is [side, first place, last place, width in metres]."""
    found, fine = [], 4
    colour = p[:, RED:BLUE + 1] / 65535
    i, slot = np.round(place).astype(int) % n, (place * fine).astype(int) % (n * fine)

    def strip(use: np.ndarray, values: np.ndarray) -> np.ndarray:
        return np.nan_to_num(ndimage.median(values[use], slot[use], np.arange(n * fine)))

    for side, way in ((0, -1), (1, 1)):
        out = way * (left - edges[i, side])

        def stripes(near: float, far: float) -> tuple[np.ndarray, np.ndarray]:
            use = (out > near) & (out < far)
            red, green, blue = (strip(use, colour[:, k]) for k in range(3))
            bright = (red + green) / 2
            tint = (bright - blue) / np.maximum(bright, 0.05)
            mean = ndimage.uniform_filter1d(tint, 13, mode="wrap")
            swing = np.sqrt(np.maximum(ndimage.uniform_filter1d(tint**2, 13, mode="wrap") - mean**2, 0))
            return swing, ndimage.median_filter(bright, 13, mode="wrap")
        swing, bright = stripes(0.35, 0.95)
        on = (swing > 0.06) & (bright > 0.6)
        on = ndimage.binary_opening(ndimage.binary_closing(on, np.ones(9)), np.ones(5 * fine))
        names, count = ndimage.label(on)
        rows = [stripes(a, a + 0.3)[0] for a in np.arange(0.3, 4, 0.2)]
        for k in range(1, count + 1):
            at = np.flatnonzero(names == k)
            across = np.array([np.median(row[at]) for row in rows])
            faded = np.flatnonzero(across < across[:3].max() / 2)
            found.append([("right", "left")[side], at[0] / fine, at[-1] / fine, round(0.35 + 0.2 * (faded[0] if len(faded) else len(rows)), 1)])
    return sorted(found, key=lambda k: k[1])


def floor_under(p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Lowest ground in each square metre, holes filled from the nearest one."""
    corner = p[:, :2].min(axis=0)
    ground = p[p[:, KIND] == GROUND]
    table = np.full(((p[:, :2].max(axis=0) - corner).astype(int) + 1), np.inf)
    np.minimum.at(table, tuple((ground[:, :2] - corner).astype(int).T), ground[:, Z])
    nearest = ndimage.distance_transform_edt(~np.isfinite(table), return_distances=False, return_indices=True)
    return corner, ndimage.median_filter(table[tuple(nearest)], 5)


def find_trees(p: np.ndarray, corner: np.ndarray, floor: np.ndarray) -> np.ndarray:
    """Position, height and crown width of each tree: the peaks of the treetops, and the crown that leads up to each."""
    leaf = p[p[:, KIND] == TREE]
    tall = leaf[:, Z] - ndimage.map_coordinates(floor, (leaf[:, :2] - corner - 0.5).T, order=1, mode="nearest")
    size, shape = 0.5, tuple(2 * np.array(floor.shape))
    cell = ((leaf[:, :2] - corner) / size).astype(int)
    top = np.zeros(shape)
    np.maximum.at(top, tuple(cell.T), tall)
    top = np.maximum(top, ndimage.median_filter(top, 3))
    smooth = ndimage.gaussian_filter(top, CROWN)
    # Walk uphill from every square until the top of a tree is reached. Squares that end at the same top are one crown.
    ring = [(a, b) for a in range(-2, 3) for b in range(-2, 3) if a * a + b * b < 6]
    index = np.arange(top.size).reshape(shape)
    best, goes = smooth.copy(), index.copy()
    for a, b in ring:
        there = np.roll(smooth, (-a, -b), (0, 1))
        better = there > best
        best[better], goes[better] = there[better], np.roll(index, (-a, -b), (0, 1))[better]
    goes = goes.ravel()
    while (further := goes[goes] != goes).any():
        goes[further] = goes[goes][further]
    leafy = top.ravel() > 1.5
    names, parts = np.unique(np.where(leafy, goes, -1), return_inverse=True)
    parts, count = parts.reshape(shape), len(names) - 1
    every = np.arange(1, count + 1)
    area = ndimage.sum(np.ones(shape), parts, every) * size**2
    height = ndimage.maximum(top, parts, every)
    spot = np.array(ndimage.center_of_mass(top, parts, every)) * size + size / 2 + corner
    found = np.column_stack([spot, height, 2 * np.sqrt(area / np.pi)])
    return found[(height >= 3) & (area >= 3)]


def find_roofs(p: np.ndarray) -> dict:
    """Roof height of the buildings in land.json, measured where the survey has a building in the same place."""
    drawn_off = np.array([2.0, 2.7])  # metres the map drawing lies from the survey, see results: checked on the track itself
    roof, ground = (p[p[:, KIND] == k][:, :3] for k in (HOUSE, GROUND))
    roofs, grounds = cKDTree(roof[:, :2]), cKDTree(ground[:, :2])
    guessed, known, none = {"close": {}, "far": {}}, [], {"close": [], "far": []}
    for group in ("close", "far"):
        for k, b in enumerate(land[group]):
            ring = outline(b) + drawn_off
            mid = ring.mean(axis=0)
            reach = np.hypot(*(ring - mid).T).max()
            if len(grounds.query_ball_point(mid, reach + 6)) < 20:
                continue
            level = np.median(ground[grounds.query(ring, k=12)[1], 2], axis=1).mean()
            i = roofs.query_ball_point(mid, reach)
            i = [j for j, yes in zip(i, inside(ring, roof[i, :2])) if yes] if i else []
            after = np.roll(ring, -1, axis=0)
            area = abs(np.sum(ring[:, 0] * after[:, 1] - after[:, 0] * ring[:, 1])) / 2
            if len(i) > 3 * area:
                tall = float(np.median(roof[i, 2]) - level)
                if b[0] == ASSUMED:
                    guessed[group][str(k)] = round(10 * tall)
                elif len(i) > 6 * area:
                    known.append(tall - b[0] / 10)
            elif b[0] == ASSUMED and not i:
                none[group].append(k)
    return {"roofs": guessed, "no_building_in_2017": none, "check": {"buildings_with_a_mapped_height": len(known), "survey_minus_map_median_m": np.median(known), "typical_gap_m": np.median(np.abs(known))}}


def inside(ring: np.ndarray, xy: np.ndarray) -> np.ndarray:
    within = np.zeros(len(xy), bool)
    for (a, b), (c, d) in zip(ring, np.roll(ring, 1, axis=0)):
        cross = (b > xy[:, 1]) != (d > xy[:, 1])
        within[cross] ^= xy[cross, 0] < (c - a) * (xy[cross, 1] - b) / (d - b) + a
    return within


def tidy(v):
    if isinstance(v, dict):
        return {k: tidy(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, np.ndarray)):
        return [tidy(x) for x in v]
    return float(f"{v:.4g}") if isinstance(v, (float, np.floating)) else int(v) if isinstance(v, np.integer) else v


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    guessed = [outline(b) for group in ("close", "far") for b in land[group] if b[0] == ASSUMED]
    everything = points(np.vstack([Lap(middle).spots[::4], *guessed]))
    roofs = find_roofs(everything)
    p = everything[cKDTree(Lap(middle).spots[::4]).query(everything[:, :2], workers=4)[0] < NEAR]
    del everything
    corner, floor = floor_under(p)
    above = p[:, Z] - ndimage.map_coordinates(floor, (p[:, :2] - corner - 0.5).T, order=1, mode="nearest")
    kinds = {str(k): {"points": int((p[:, KIND] == k).sum()), "height_above_ground_m_10_50_90": np.percentile(above[p[:, KIND] == k], [10, 50, 90])} for k in (GROUND, TREE, HOUSE, OTHER, REST)}

    low_things = p[np.isin(p[:, KIND], (GROUND, OTHER, REST))]
    lap, edges, shift, fitted = align(low_things)
    place, left = lap.find(low_things[:, :2])
    use = on_road(low_things, place, left, edges)
    right, far = np.maximum(edges[:, 0], low - 1.5), np.minimum(edges[:, 1], high + 1.5)
    centre = (right + far) / 2
    road = measure_road(low_things[use], place[use], left[use], centre)
    bank = road[:, 0]
    checks = check_road(road, low_things[use], place[use], left[use], centre)
    sure = np.hypot(road[:, 1], checks["flights"]["sd"] / np.sqrt(2))  # passes disagree by more than the points' own scatter explains

    driven = road[:, 2] + bank * (right + (line - low) / (high - low) * (far - right) - centre)
    old, level = np.array(circuit["height"]), driven.min()
    gap = driven - old
    heights = {"zero_m": level, "survey_minus_cars_m": gap.mean(), "sd_m": gap.std(), "worst_m": np.abs(gap - gap.mean()).max(), "middle_of_road_sd_m": (road[:, 2] - old).std(),
               "range_m": {"survey": np.ptp(driven), "cars": np.ptp(old)}, "slope_sd_difference": np.std(np.diff(gap)) / STEP}

    kerbs = find_kerbs(low_things, place, left, edges)
    trees = find_trees(p, corner, floor)
    half = rng.random(len(p)) < 0.5
    one, two = (find_trees(p[k], corner, floor) for k in (half, ~half))
    near, match = cKDTree(two[:, :2]).query(one[:, :2])
    same = near < 2
    tree_check = {"found": len(trees), "halves_found": [len(one), len(two)], "same_tree_within_2_m": same.mean(), "height_gap_typical_m": np.median(np.abs(one[same, 2] - two[match[same], 2])),
                  "crown_gap_typical_m": np.median(np.abs(one[same, 3] - two[match[same], 3])), "height_m_10_50_90": np.percentile(trees[:, 2], [10, 50, 90])}
    at, out = lap.find(trees[:, :2])
    k = np.round(at).astype(int) % n
    beyond = np.maximum(out - edges[k, 1], edges[k, 0] - out)
    trees[:, :2] -= shift[k]  # back to where the circuit file has the road, so they stand the right distance from it
    trees = trees[(beyond > 2)][np.argsort(beyond[beyond > 2])]

    page = {
        "credit": "Measured from the city of Sao Paulo's 2017 laser survey (Prefeitura de Sao Paulo, GeoSampa), GPL 3, https://registry.opendata.aws/pmsp-lidar/",
        "note": "One value for each of the 862 places in circuit.json unless said otherwise. bank: rise of the road to the left for each metre across, in thousandths, and bankError its standard error. "
                "height: of the racing line above its lowest point, in centimetres. shift: how far to move each point of `middle` to where the survey has the road, x then y, in centimetres; "
                "right and left: the edges of the tarmac from there, in decimetres. trees: x, y, height and crown width in decimetres, in circuit.json's axes, nearest the road first. "
                "kerbs: side, first and last place, width in decimetres. roofs: measured heights in decimetres for buildings in land.json that were given 5 m, by their number in `close` and `far`; gone: those with nothing standing there in 2017.",
        "bank": np.round(1000 * bank).astype(int).tolist(), "bankError": round(float(1000 * np.median(sure)), 1), "height": np.round(100 * (driven - level)).astype(int).tolist(),
        "shift": np.round(100 * shift).astype(int).ravel().tolist(), "right": np.round(10 * edges[:, 0]).astype(int).tolist(), "left": np.round(10 * edges[:, 1]).astype(int).tolist(),
        "trees": np.round(10 * trees).astype(int).tolist(), "kerbs": [[s, a, b, round(10 * w)] for s, a, b, w in kerbs], "roofs": roofs["roofs"], "gone": roofs["no_building_in_2017"]}
    text = json.dumps(page, separators=(",", ":")) + "\n"
    (PAGE / "survey.json").write_text(text)
    kept = HERE / "results" / "survey.json"
    lap_model = json.loads(kept.read_text()).get("lap_model") if kept.exists() else None  # tried on a copy of the engine, not by this script
    report = {"classes": kinds, "alignment": fitted, "bank": {**checks, "error": np.median(sure)}, "corners": (turns := corners(bank, lap)), "described_elsewhere": compare(bank, turns), "height": heights, "trees": {**tree_check, "kept": len(trees)},
              "kerbs": [[s, a, b, w] for s, a, b, w in kerbs], "roofs": {"measured": {g: len(v) for g, v in roofs["roofs"].items()}, **{k: v for k, v in roofs.items() if k != "roofs"}},
              **({"lap_model": lap_model} if lap_model else {})}
    kept.write_text(json.dumps(tidy(report), indent=1) + "\n")
    print(json.dumps(tidy({k: v for k, v in report.items() if k != "lap_model"}), indent=1), len(text), "bytes")


if __name__ == "__main__":
    main()
