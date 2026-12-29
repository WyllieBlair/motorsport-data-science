"""A point-mass car driven round a line as fast as physics allows.

The car is a single point with one grip circle. At every point of the line its
speed is held down by cornering grip, by how hard it could have accelerated
since the last corner, and by how hard it must brake for the next.
"""

from dataclasses import astuple, dataclass, fields, replace

import numpy as np

G = 9.81  # m/s2
TOP_SPEED = 130.0  # m/s, above anything the car can reach


@dataclass(frozen=True)
class Car:
    """Every property may also be an array, to run many cars at once."""

    grip: float = 1.7  # tyre friction coefficient
    downforce: float = 5.0  # lift area ClA, m2
    drag: float = 1.3  # drag area CdA, m2
    power: float = 750e3  # W at the wheels
    mass: float = 808.0  # kg, 2024 minimum weight plus about 10 kg of fuel
    traction: float = 0.6  # share of the grip that the driven wheels can use to accelerate
    braking: float = 0.9  # share of the grip that is used to brake
    open_drag: float = 1.0  # share of the drag left when the rear wing flap (DRS) is open
    agility: float = 1e3  # rad/s2, how quickly the car can start or stop turning

    def scaled(self, **factors: float) -> "Car":
        return replace(self, **{name: getattr(self, name) * f for name, f in factors.items()})


def stack(cars: list[Car]) -> Car:
    return Car(*(np.array(values, dtype=float) for values in zip(*map(astuple, cars))))


def corner_speed(car: Car, curvature: np.ndarray, density: float) -> np.ndarray:
    """Highest speed at which grip holds the car on each point of the line."""
    curvature = np.abs(curvature)
    # mass * v^2 * k = grip * (mass * g + density / 2 * downforce * v^2)
    spare = car.mass * curvature - car.grip * 0.5 * density * car.downforce
    square = np.where(spare > 0, car.grip * car.mass * G / np.where(spare > 0, spare, 1.0), np.inf)
    return np.minimum(np.sqrt(square), TOP_SPEED)


def turning_speed(car: Car, step: np.ndarray, curvature: np.ndarray) -> np.ndarray:
    """Highest speed at which the car can keep up with how quickly the line bends.

    At speed v on curvature k the car turns at v * k, so it must gain turning
    speed at v^2 times the change of curvature per metre.
    """
    change = np.abs(np.roll(curvature, -1, axis=0) - np.roll(curvature, 1, axis=0))
    change = change / (step + np.roll(step, 1, axis=0))
    return np.sqrt(car.agility / np.maximum(change, car.agility / TOP_SPEED**2))


def drive(car: Car, step: np.ndarray, curvature: np.ndarray, density: float,
          flap: np.ndarray | None = None) -> np.ndarray:
    """Speed at each point of a closed line, in m/s.

    step is the distance from each point to the next and curvature is in 1/m.
    With arrays in car, the result has one column per car. Curvature may also
    have one column per line, and step likewise. flap marks the points where DRS is open.
    """
    shape = np.broadcast_shapes(np.shape(car.grip), np.shape(car.mass), np.shape(curvature)[1:],
                                *(np.shape(getattr(car, f.name)) for f in fields(car)))
    flat = curvature.reshape(len(curvature), *([1] * len(shape))) if curvature.ndim == 1 else curvature
    steps = step.reshape(len(step), *([1] * len(shape))) if step.ndim == 1 else step
    signed = np.broadcast_to(flat, (len(step), *shape))
    flat = np.abs(signed)
    steps = np.broadcast_to(steps, (len(step), *shape))
    limit = np.minimum(corner_speed(car, flat, density), turning_speed(car, steps, signed))
    lift, resist = 0.5 * density * car.downforce / car.mass, 0.5 * density * car.drag / car.mass
    drags = (resist, resist * car.open_drag)
    flap = np.zeros(len(step), dtype=int) if flap is None else np.asarray(flap, dtype=int)
    push = car.power / car.mass
    square = limit**2
    n = len(step)

    def spare_grip(v2, k):
        total = car.grip * (G + lift * v2)
        return np.sqrt(np.maximum(total**2 - (v2 * k) ** 2, 0.0))

    # Start both sweeps at the slowest corner. Its speed is usually certain, so one
    # lap of each is enough. If a sweep lowers it, go round again.
    start = int(square.reshape(n, -1).max(axis=1).argmin())
    for _ in range(3):
        before = square[start].copy()
        for i in range(start, start + n):
            a, b = i % n, (i + 1) % n
            v2 = square[a]
            force = np.minimum(push / np.sqrt(v2), car.traction * spare_grip(v2, flat[a]))
            square[b] = np.minimum(square[b], v2 + 2 * steps[a] * (force - drags[flap[a]] * v2))
        for i in range(start + n, start, -1):
            a, b = i % n, (i - 1) % n
            v2 = square[a]
            slow = car.braking * spare_grip(v2, flat[a]) + drags[flap[b]] * v2
            square[b] = np.minimum(square[b], v2 + 2 * steps[b] * slow)
        if np.array_equal(before, square[start]):
            break
    return np.sqrt(square)


def lap_time(speed: np.ndarray, step: np.ndarray) -> np.ndarray:
    """Seconds round the lap, with constant acceleration between points."""
    after = np.roll(speed, -1, axis=0)
    steps = step.reshape(len(step), *([1] * (speed.ndim - 1))) if step.ndim == 1 else step
    return (2 * steps / (speed + after)).sum(axis=0)
