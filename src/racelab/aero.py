"""Predict what air does to a wing or a car from few simulations.

Two pieces. `panel` works out the ideal, frictionless flow round an upside-down wing near the ground, straight
from its shape. `GP` is a small Gaussian process: a curve fit that also says how unsure it is. `Wing` puts them
together, so the learned part only has to supply what the ideal flow leaves out: friction and stalling air.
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


def panel(h_c: float, alpha_deg: float, camber: float, thickness: float, n: int = PANELS) -> dict:
    """Ideal flow round the wing: downforce, and the pressure along it. The ground is a mirror image of the wing."""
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
    vu, vv = -sv, su
    np.fill_diagonal(vu, -ny / 2), np.fill_diagonal(vv, nx / 2)
    iu, iv = _influence(px, py, x1, -y1, x2, -y2)
    su, sv = su + iu, sv + iv
    vu, vv = vu + iv, vv - iu  # the mirrored vortex spins the other way
    count = len(px)
    system, right = np.zeros((count + 1, count + 1)), np.zeros(count + 1)
    system[:count, :count] = su * nx[:, None] + sv * ny[:, None]
    system[:count, count] = (vu * nx[:, None] + vv * ny[:, None]).sum(1)
    right[:count] = -nx
    # Air must leave the trailing edge smoothly: equal speed off the two panels that meet there.
    for i in (0, count - 1):
        system[count, :count] += su[i] * tx[i] + sv[i] * ty[i]
        system[count, count] += (vu[i] * tx[i] + vv[i] * ty[i]).sum()
        right[count] -= tx[i]
    strength = np.linalg.solve(system, right)
    u = 1 + su @ strength[:-1] + vu.sum(1) * strength[-1]
    v = sv @ strength[:-1] + vv.sum(1) * strength[-1]
    cp = 1 - u**2 - v**2
    return {"cl": float(np.sum(cp * ny * length)), "x": px, "y": py, "cp": cp, "facing_down": ny < 0,
            "suction": float(-cp.min()), "leak": float(np.abs(u * nx + v * ny).max())}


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

    def predict(self, x) -> tuple[np.ndarray, np.ndarray]:
        """Best guess and one standard deviation."""
        z = (np.asarray(x, float) - self.x_mean) / self.x_sd
        size, noise = np.exp(self.theta[-2]), np.exp(self.theta[-1])
        h = self._trend(z)
        cross = self._kernel(z, self.z, self.lengths, size) + 4 * h @ self._trend(self.z).T
        spread = size + 4 * (h**2).sum(1) + noise - np.einsum("ij,ji->i", cross, cho_solve(self.chol, cross.T))
        return self.y_mean + self.y_sd * cross @ self.weights, self.y_sd * np.sqrt(np.maximum(spread, 1e-12))


def ideal(x) -> np.ndarray:
    """Ideal downforce and strongest suction for each row of ride height, angle, camber and thickness."""
    found = [panel(*row) for row in np.asarray(x, float)]
    return np.array([[f["cl"], f["suction"]] for f in found])


def features(x) -> np.ndarray:
    """Ride height counts by its ratio: going from 0.1 to 0.2 changes the flow about as much as 0.2 to 0.4."""
    x = np.array(x, float)
    x[:, 0] = np.log(x[:, 0])
    return x


def informed(x, flow) -> np.ndarray:
    """The four settings, with what the ideal flow says about them."""
    return np.column_stack([features(x), flow[:, 0], np.log(flow[:, 1])])


@dataclass
class Wing:
    """Downforce and drag of a wing near the ground. With `physics` off it learns from the four settings alone."""

    physics: bool = True

    def fit(self, x, downforce, drag, flow=None, starts: int = 3) -> "Wing":
        flow = ideal(x) if flow is None else flow
        inputs = informed(x, flow) if self.physics else features(x)
        # With physics, learn only the share of the ideal downforce that survives friction.
        lift = np.log(downforce / flow[:, 0]) if self.physics else np.asarray(downforce, float)
        self.lift, self.drag = GP().fit(inputs, lift, starts), GP().fit(inputs, np.log(drag), starts)
        return self

    def predict(self, x, flow=None) -> dict:
        flow = ideal(x) if flow is None else flow
        inputs = informed(x, flow) if self.physics else features(x)
        lift, lift_sd = self.lift.predict(inputs)
        if self.physics:
            lift = np.exp(lift) * flow[:, 0]
            lift_sd = lift_sd * lift
        drag, drag_sd = self.drag.predict(inputs)
        drag = np.exp(drag)
        return {"cl": lift, "cl_sd": lift_sd, "cd": drag, "cd_sd": drag_sd * drag}


def breaking_point(promised, steady) -> float:
    """The ideal downforce that best separates simulations that settled from those that never did."""
    promised, steady = np.asarray(promised), np.asarray(steady, bool)
    cuts = np.sort(promised)
    cuts = (cuts[1:] + cuts[:-1]) / 2
    return float(max(cuts, key=lambda c: (promised[steady] < c).mean() + (promised[~steady] >= c).mean()))
