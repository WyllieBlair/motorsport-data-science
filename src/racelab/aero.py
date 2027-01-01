"""Predict what air does to a wing or a car from few simulations.

Three pieces. `panel` works out the ideal, frictionless flow round an upside-down wing near the ground, straight
from its shape. `friction` adds the slow layer of air that sticks to the wing, which thickens it and spoils its
pull. `GP` is a small Gaussian process: a curve fit that also says how unsure it is. `Wing` puts them together, so
the learned part only has to supply what the theory still gets wrong.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.linalg import cho_factor, cho_solve
from scipy.optimize import minimize

INPUTS = ["h_c", "alpha_deg", "camber", "thickness"]
PANELS = 60  # on each side of the wing


def section(camber: float, thickness: float, n: int = PANELS) -> np.ndarray:
    """An upright NACA four-digit wing section, chord 1, from the trailing edge along the bottom, back over the top."""
    p = 0.4
    x = 0.5 * (1 - np.cos(np.linspace(0, np.pi, n + 1)))
    half = 5 * thickness * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)
    front = x < p
    line = np.where(front, camber / p**2 * (2 * p * x - x**2), camber / (1 - p) ** 2 * (1 - 2 * p + 2 * p * x - x**2))
    slope = np.arctan(np.where(front, 2 * camber / p**2 * (p - x), 2 * camber / (1 - p) ** 2 * (p - x)))
    upper = np.column_stack([x - half * np.sin(slope), line + half * np.cos(slope)])
    lower = np.column_stack([x + half * np.sin(slope), line - half * np.cos(slope)])
    return np.vstack([lower[::-1], upper[1:]])


def placed(h_c: float, alpha_deg: float, camber: float, thickness: float, n: int = PANELS) -> np.ndarray:
    """The section turned upside down, nose down by `alpha_deg`, with its lowest point `h_c` chords above the ground."""
    xy = section(camber, thickness, n) * [1, -1]
    a = np.deg2rad(alpha_deg)
    x, y = xy[:, 0] - 0.25, xy[:, 1]
    xy = np.column_stack([np.cos(a) * x - np.sin(a) * y + 0.25, np.sin(a) * x + np.cos(a) * y])
    xy[:, 1] += h_c - xy[:, 1].min()
    return xy[::-1]  # clockwise order for the solver once mirrored


def _influence(px, py, x1, y1, x2, y2):
    """Air speed at each point from a source spread along each panel (strength 1). A vortex is the same, turned 90 degrees."""
    dx, dy = x2 - x1, y2 - y1
    length = np.hypot(dx, dy)
    c, s = dx / length, dy / length
    rx, ry = px[:, None] - x1, py[:, None] - y1
    along, off = rx * c + ry * s, -rx * s + ry * c
    u = np.log((along**2 + off**2) / ((along - length) ** 2 + off**2)) / (4 * np.pi)
    v = (np.arctan2(off, along - length) - np.arctan2(off, along)) / (2 * np.pi)
    return u * c - v * s, u * s + v * c


def _flow(h_c, alpha_deg, camber, thickness, n):
    """The panels of the wing, and the equations for the air round them. The ground is a mirror image of the wing."""
    xy = placed(h_c, alpha_deg, camber, thickness, n)
    x1, y1, x2, y2 = xy[:-1, 0], xy[:-1, 1], xy[1:, 0], xy[1:, 1]
    px, py = (x1 + x2) / 2, (y1 + y2) / 2
    length = np.hypot(x2 - x1, y2 - y1)
    tx, ty = (x2 - x1) / length, (y2 - y1) / length
    turn = np.sign(np.sum(x1 * y2 - x2 * y1))  # which way round the points go
    nx, ny = ty * turn, -tx * turn
    su, sv = _influence(px, py, x1, y1, x2, y2)
    # A point on its own panel: the source pushes outwards on both sides, so take the outside.
    np.fill_diagonal(su, nx / 2), np.fill_diagonal(sv, ny / 2)
    vu, vv = -sv, su.copy()
    iu, iv = _influence(px, py, x1, -y1, x2, -y2)
    su, sv = su + iu, sv + iv
    vu, vv = vu + iv, vv - iu  # the mirrored vortex spins the other way
    count = len(px)
    across, along = np.zeros((count + 1, count + 1)), np.zeros((count, count + 1))
    across[:count, :count] = su * nx[:, None] + sv * ny[:, None]
    across[:count, count] = (vu * nx[:, None] + vv * ny[:, None]).sum(1)
    along[:, :count] = su * tx[:, None] + sv * ty[:, None]
    along[:, count] = (vu * tx[:, None] + vv * ty[:, None]).sum(1)
    across[count] = along[0] + along[-1]  # air must leave the trailing edge smoothly: equal speed off both sides
    return {"solve": np.linalg.inv(across), "along": along, "right": np.r_[-nx, -tx[0] - tx[-1]], "x": px, "y": py,
            "tx": tx, "ny": ny, "length": length}


def panel(h_c: float, alpha_deg: float, camber: float, thickness: float, n: int = PANELS) -> dict:
    """Ideal flow round the wing: downforce, and the pressure along it."""
    f = _flow(h_c, alpha_deg, camber, thickness, n)
    speed = f["along"] @ (f["solve"] @ f["right"]) + f["tx"]
    cp = 1 - speed**2
    return {"cl": float(np.sum(cp * f["ny"] * f["length"])), "x": f["x"], "y": f["y"], "cp": cp, "suction": float(-cp.min())}


REYNOLDS = 5e5  # of the simulations: a 0.3 m wing at 25 m/s
STALLED = 2.4  # shape factor at which the slow layer has come away. It is held there, because this theory can't follow it further.
ROUNDS, KEPT = 80, 10  # the air and the slow layer take turns, and the answer is the mean of the last few rounds
EARLY, STEP = 50, 0.07  # each turn moves a little way. After the early ones the moves shrink, or the two chase each other for ever.


def _entrained(shape):
    return np.where(shape <= 1.6, 3.3 + 0.8234 * (shape - 1.1) ** -1.287, 3.3 + 1.5501 * (shape - 0.6778) ** -3.064)


def _shape(entrained):
    if entrained >= 5.3:
        return 1.1 + ((entrained - 3.3) / 0.8234) ** (-1 / 1.287)
    return min(0.6778 + ((entrained - 3.3) / 1.5501) ** (-1 / 3.064), STALLED)


FLOOR = float(_entrained(np.array(STALLED)))


def slow_layer(s, speed):
    """Head's method: how the layer of slow air grows along one side of the wing, from the front to the back.

    Returns its momentum thickness and shape factor at each point, and how far along it comes away (1 if it never does)."""
    speed = np.maximum(speed, 0.05)
    thick = max(0.036 * s[0] * (speed[0] * s[0] * REYNOLDS) ** -0.2, 1e-5)
    shape = 1.4
    entrained = float(_entrained(np.array(shape)))
    out, away = [(thick, shape)], 1.0
    for i in range(1, len(s)):
        step, rise = (s[i] - s[i - 1]) / 6, (speed[i] - speed[i - 1]) / 6
        for j in range(6):
            u, nxt = speed[i - 1] + rise * j, speed[i - 1] + rise * (j + 1)
            mid = (u + nxt) / 2
            drag = 0.246 * 10 ** (-0.678 * shape) * max(mid * thick * REYNOLDS, 20) ** -0.268
            grown = max(thick + step * drag / 2 - (shape + 2) * thick / mid * rise, 1e-6)
            drawn_in = 0.0306 * (entrained - 3) ** -0.6169
            entrained = max((u * thick * entrained + step * mid * drawn_in) / (nxt * grown), FLOOR)
            thick, shape = grown, _shape(entrained)
        out.append((thick, shape))
        if away == 1 and shape >= STALLED - 1e-3:
            away = s[i] / s[-1]
    return *np.array(out).T, away


def friction(h_c: float, alpha_deg: float, camber: float, thickness: float, n: int = PANELS) -> dict:
    """The ideal flow with the slow layer added. The layer pushes the outer air away from the wing, like a thicker wing would."""
    f = _flow(h_c, alpha_deg, camber, thickness, n)
    count, pushed = len(f["x"]), np.zeros(len(f["x"]))
    kept = []
    for turn in range(ROUNDS):
        right = f["right"].copy()
        right[:count] += pushed
        speed = f["along"] @ (f["solve"] @ right) + f["tx"]
        flips = np.flatnonzero(np.diff(np.sign(speed)))
        front = int(flips[np.argmin(np.abs(f["x"][flips] - f["x"].min()))])  # where the air divides
        push, drag = np.zeros(count), 0.0
        for side in (np.arange(front + 1, count), np.arange(front, -1, -1)):
            s = np.cumsum(f["length"][side]) - f["length"][side] / 2
            edge = np.abs(speed[side])
            thick, shape, away = slow_layer(s, edge)
            push[side] = np.gradient(edge * thick * shape, s)
            drag += 2 * thick[-1] * edge[-1] ** ((shape[-1] + 5) / 2)  # Squire and Young's formula
        if turn >= ROUNDS - KEPT:
            cl = np.sum((1 - speed**2 - pushed**2) * f["ny"] * f["length"])
            kept.append((cl, drag, thick[-1], away))  # the last side is the underside, which does the work
        move = STEP * min(1, (EARLY / max(turn, 1)) ** 2)
        pushed = (1 - move) * pushed + move * np.clip(push, -0.3, 0.3)
    return dict(zip(("cl", "cd", "layer", "away"), map(float, np.mean(kept, 0))))


@dataclass
class GP:
    """Gaussian process with one length per input and a straight-line trend. Small enough to run in a web page."""

    noise_floor: float = 1e-4
    lengths: np.ndarray = field(default=None, repr=False)

    def _kernel(self, a, b, lengths, size):
        d = np.sqrt(np.maximum(((a[:, None] - b[None]) ** 2 / lengths**2).sum(2), 0)) * np.sqrt(5)
        return size * (1 + d + d**2 / 3) * np.exp(-d)

    def _trend(self, z):
        return np.column_stack([np.ones(len(z)), z])

    def _solve(self, theta, z, y):
        lengths, size, noise = np.exp(theta[:-2]), np.exp(theta[-2]), np.exp(theta[-1])
        h = self._trend(z)
        # A wide prior on the trend, so far from any data the prediction becomes a straight line and not a constant.
        cov = self._kernel(z, z, lengths, size) + 4 * h @ h.T + (noise + self.noise_floor**2) * np.eye(len(z))
        chol = cho_factor(cov, lower=True)
        return chol, cho_solve(chol, y)

    def fit(self, x, y, starts: int = 3, seed: int = 0) -> "GP":
        x, y = np.asarray(x, float), np.asarray(y, float)
        self.x_mean, self.x_sd = x.mean(0), x.std(0)
        self.y_mean, self.y_sd = y.mean(), y.std()
        z, t = (x - self.x_mean) / self.x_sd, (y - self.y_mean) / self.y_sd
        k = z.shape[1]

        def cost(theta):
            try:
                chol, a = self._solve(theta, z, t)
            except np.linalg.LinAlgError:
                return 1e6
            # Mild preference for sensible sizes, which keeps fits from a handful of points from going wild.
            prior = ((theta[:k] - np.log(3)) ** 2).sum() / (2 * 1.5**2) + (theta[k]) ** 2 / (2 * 2**2)
            return 0.5 * t @ a + np.log(np.diag(chol[0])).sum() + prior

        rng = np.random.default_rng(seed)
        best = None
        for i in range(starts):
            start = np.r_[np.full(k, np.log(3.0)), 0.0, np.log(1e-3)]
            if i:
                start += rng.normal(0, 0.8, k + 2)
            found = minimize(cost, start, method="L-BFGS-B", bounds=[(-1.5, 5)] * k + [(-7, 5), (-16, 0)])
            if best is None or found.fun < best.fun:
                best = found
        self.theta, self.z = best.x, z
        self.lengths = np.exp(best.x[:k])
        self.chol, self.weights = self._solve(best.x, z, t)
        return self

    def with_rows(self, x, y) -> "GP":
        """The same settings, learned from these rows instead. Quick, because nothing is searched for."""
        z = (np.asarray(x, float) - self.x_mean) / self.x_sd
        new = GP(self.noise_floor, self.lengths)
        new.x_mean, new.x_sd, new.y_mean, new.y_sd, new.theta, new.z = self.x_mean, self.x_sd, self.y_mean, self.y_sd, self.theta, z
        new.chol, new.weights = self._solve(self.theta, z, (np.asarray(y, float) - self.y_mean) / self.y_sd)
        return new

    def left_out(self) -> np.ndarray:
        """How far each point it learned from would have been missed without that point, in standard deviations."""
        inverse = cho_solve(self.chol, np.eye(len(self.z)))
        return self.weights / np.sqrt(np.diag(inverse))

    def predict(self, x) -> tuple[np.ndarray, np.ndarray]:
        """Best guess and one standard deviation."""
        z = (np.asarray(x, float) - self.x_mean) / self.x_sd
        size, noise = np.exp(self.theta[-2]), np.exp(self.theta[-1])
        h = self._trend(z)
        cross = self._kernel(z, self.z, self.lengths, size) + 4 * h @ self._trend(self.z).T
        spread = size + 4 * (h**2).sum(1) + noise - np.einsum("ij,ji->i", cross, cho_solve(self.chol, cross.T))
        return self.y_mean + self.y_sd * cross @ self.weights, self.y_sd * np.sqrt(np.maximum(spread, 1e-12))


THEORY = ["ideal", "cl", "cd", "layer"]


def theory(row) -> list[float]:
    """Everything the theory says about one wing: ideal downforce, then downforce, drag and slow layer with friction."""
    slow = friction(*row)
    return [panel(*row)["cl"], slow["cl"], slow["cd"], slow["layer"]]


def features(x) -> np.ndarray:
    """Ride height counts by its ratio: going from 0.1 to 0.2 changes the flow about as much as 0.2 to 0.4."""
    x = np.array(x, float)
    x[:, 0] = np.log(x[:, 0])
    return x


@dataclass
class Wing:
    """Downforce and drag of a wing near the ground.

    `start` is what it builds on: "friction" (the full theory), "ideal" (without friction) or "nothing" (the four settings alone).
    With a theory it learns only the share of the theory's downforce that is left in the simulation."""

    start: str = "friction"

    def _inputs(self, x, said):
        x = features(x)
        if self.start == "friction":
            return np.column_stack([x, np.log(said[:, 1]), np.log(said[:, 3])]), np.column_stack([x, np.log(said[:, 1]), np.log(said[:, 3]), np.log(said[:, 2])])
        if self.start == "ideal":
            return (np.column_stack([x, np.log(said[:, 0])]),) * 2
        return x, x

    def _base(self, said):
        return {"friction": said[:, 1], "ideal": said[:, 0], "nothing": np.ones(len(said))}[self.start]

    def fit(self, x, downforce, drag, said, starts: int = 3) -> "Wing":
        """`said` is what the theory said of each wing: rows of `theory`."""
        for_lift, for_drag = self._inputs(x, said)
        self.lift = GP().fit(for_lift, np.log(downforce / self._base(said)), starts)
        self.drag = GP().fit(for_drag, np.log(drag), starts)
        return self

    def predict(self, x, said) -> dict:
        for_lift, for_drag = self._inputs(x, said)
        lift, lift_sd = self.lift.predict(for_lift)
        drag, drag_sd = self.drag.predict(for_drag)
        lift, drag = np.exp(lift) * self._base(said), np.exp(drag)
        return {"cl": lift, "cl_sd": lift_sd * lift, "cd": drag, "cd_sd": drag_sd * drag}


def breaking_point(promised, steady) -> float:
    """The ideal downforce that best separates simulations that settled from those that never did."""
    promised, steady = np.asarray(promised), np.asarray(steady, bool)
    cuts = np.sort(promised)
    cuts = (cuts[1:] + cuts[:-1]) / 2
    return float(max(cuts, key=lambda c: (promised[steady] < c).mean() + (promised[~steady] >= c).mean()))
