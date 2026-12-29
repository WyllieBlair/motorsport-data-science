"""The forces on a car round a real pole lap, and what holds it back at each point.

Speed, throttle and brake are measured. Weight on the tyres and drag come from the
car fitted in `racelab.carfit`, and sideways force from the measured speed and the
bend of the published racing line.
"""

from dataclasses import dataclass

import numpy as np

from racelab import telemetry
from racelab.carfit import Circuit
from racelab.laptime import G, Car
from racelab.tracks import smooth

LIMITS = ["Power", "Brakes", "Corner"]  # flat out, braking, or neither: held back by grip in a corner
SMOOTH = 15.0  # metres, averaging width of the forces, as speed is sampled about every 15 metres
BLINK, STRAIGHT = 0.5, 1.5  # seconds and g: a shorter throttle dip with less cornering is a gear change


@dataclass
class Forces:
    """One value for each point of the line. Forces are in g, so 1 is the car's own weight."""

    speed: np.ndarray  # m/s
    throttle: np.ndarray  # percent
    brake: np.ndarray  # 0 to 1
    seconds: np.ndarray  # from this point to the next
    side: np.ndarray  # cornering, left positive
    ahead: np.ndarray  # speeding up, negative when slowing
    drag: np.ndarray
    downforce: np.ndarray
    limit: np.ndarray  # index into LIMITS

    @property
    def tyres(self) -> np.ndarray:
        """Everything the tyres push with. They must also overcome drag, which helps when braking."""
        return np.hypot(self.side, self.ahead + self.drag)

    @property
    def grip(self) -> np.ndarray:
        """Tyre force as a share of the weight on the tyres."""
        return self.tyres / (1 + self.downforce)

    def share(self) -> np.ndarray:
        """Share of the lap time spent against each limit."""
        return np.array([self.seconds[self.limit == i].sum() for i in range(len(LIMITS))]) / self.seconds.sum()


def without_blinks(limit: np.ndarray, seconds: np.ndarray, side: np.ndarray) -> np.ndarray:
    """Count a very short dip of the throttle on a straight, between two flat out stretches, as flat out."""
    out = limit.copy()
    edges = np.flatnonzero(np.diff(limit)) + 1
    for start, end in zip(edges, edges[1:]):
        short = seconds[start:end].sum() < BLINK and np.abs(side[start:end]).max() < STRAIGHT
        if short and limit[start] == 2 and limit[start - 1] == limit[end] == 0:
            out[start:end] = 0
    return out


def forces(circuit: Circuit, trace: telemetry.Trace, car: Car) -> Forces:
    """The forces on the pole lap, at every point of the circuit's line."""
    n = len(circuit.step)
    place = np.arange(n) / n

    def on_line(values: np.ndarray) -> np.ndarray:
        return np.interp(place, circuit.where, values, period=1)

    speed, throttle, brake = on_line(trace.speed), on_line(trace.throttle), on_line(trace.brake)
    even = float(circuit.step.mean())
    slope = (np.roll(speed**2, -1) - np.roll(speed**2, 1)) / (4 * even)  # v dv/ds
    press = 0.5 * circuit.density * speed**2 / (car.mass * G)
    limit = np.where(brake >= 0.5, 1, np.where(throttle >= telemetry.FULL_THROTTLE, 0, 2))
    seconds = 2 * circuit.step / (speed + np.roll(speed, -1))
    side = smooth(speed**2 * circuit.curvature, even, SMOOTH) / G
    limit = without_blinks(limit, seconds, side)
    return Forces(speed, throttle, brake, seconds * circuit.pole / seconds.sum(), side,
                  smooth(slope, even, SMOOTH) / G, press * car.drag * np.where(circuit.flap, car.open_drag, 1.0),
                  press * car.downforce, limit)


def tyre_work(f: Forces) -> float:
    """How hard one lap works the tyres, in units that only compare circuits.

    A tyre wears where it slides. Below its limit a tyre slides more the greater the
    share of its grip in use, so the heat made is force times that share times distance.
    """
    metres = f.speed * f.seconds
    return float((f.tyres * f.grip * metres).sum())
