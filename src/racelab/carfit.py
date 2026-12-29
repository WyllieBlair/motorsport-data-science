"""Fit the point-mass car to real pole laps."""

from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import least_squares

from racelab import openf1, telemetry, tracks
from racelab.laptime import Car, drive, lap_time

STEP = 5.0  # metres between points of the line
SMOOTH = 8.0  # metres, averaging width of the curvature, which the drawn lines leave jagged
MAX_MISMATCH = 8.0  # metres between the drawn line and the real one before a layout is called different
FITTED = ["grip", "downforce", "drag", "power", "traction", "braking", "open_drag"]


@dataclass
class Circuit:
    name: str
    year: int
    mismatch: float  # metres
    step: np.ndarray
    curvature: np.ndarray
    density: float  # air, kg/m3
    pole: float  # seconds
    driver: str
    where: np.ndarray  # place of each telemetry point on the line, as a share of the lap
    speed: np.ndarray  # real, m/s
    real: np.ndarray  # the reference line through real positions, in the feed's own axes
    along: np.ndarray  # place of each telemetry point on it, as a share of the lap
    opened: np.ndarray  # whether DRS was open at each telemetry point
    flap: np.ndarray  # and at each point of the line
    compound: str = ""  # tyre on the pole lap

    def on(self, line: np.ndarray) -> "Circuit":
        """The same lap and air on a different line, given as points evenly spaced along it."""
        shift, mismatch, _ = tracks.match(line, self.real)
        step, curvature = tracks.geometry(line)
        where = (self.along + shift / tracks.EVEN) % 1
        flap = np.interp(np.arange(len(line)) / len(line), where, self.opened, period=1) > 0.5
        return replace(self, mismatch=mismatch, step=step, curvature=tracks.smooth(curvature, step.mean(), SMOOTH),
                       where=where, flap=flap)

    def simulate(self, car: Car) -> np.ndarray:
        return drive(car, self.step, self.curvature, self.density, self.flap)

    def time(self, car: Car) -> np.ndarray:
        return lap_time(self.simulate(car), self.step)

    def compare(self, speed: np.ndarray) -> np.ndarray:
        """Simulated speed at each telemetry point."""
        return np.interp(self.where, np.arange(len(speed)) / len(speed), speed, period=1)


def load(name: str, year: int) -> Circuit | None:
    """The pole lap of a dry qualifying session, on the TUM racing line."""
    session, rows = telemetry.load_session(year, name)
    if session is None:
        return None
    pole = telemetry.pole_lap(session, rows)
    weather = openf1.get("weather", session_key=openf1.session_key(year, name, "Qualifying"))
    density = (weather["pressure"] * 100 / (287.05 * (weather["air_temperature"] + 273.15))).mean()
    along = (session.grid + session.lines[0]) / session.reference.length
    empty = np.empty(0)
    circuit = Circuit(name, year, 0.0, empty, empty, density, session.laps[pole].duration, session.laps[pole].driver,
                      empty, session.traces[pole].speed, session.reference.points[:, :2], along % 1,
                      session.traces[pole].flap, empty, session.laps[pole].compound)
    return circuit.on(tracks.resample(tracks.read("racelines", name), STEP))


def fit(circuits: list[Circuit], start: Car = Car(), names: list[str] = FITTED) -> Car:
    """The car whose simulated laps best match the real speed traces.

    The error is in time per metre, so its sum over a lap is the lap time error.
    """
    base = np.array([getattr(start, n) for n in names])

    def car(x: np.ndarray) -> Car:
        return start.scaled(**dict(zip(names, x)))

    def errors(x: np.ndarray) -> np.ndarray:
        # Every fifth point, in milliseconds per metre. Soft, because lines and layouts differ in places.
        return np.concatenate([1000 * (1 / c.compare(c.simulate(car(x))) - 1 / c.speed)[::5] for c in circuits])

    found = least_squares(errors, np.ones(len(base)), bounds=(0.2, 5), diff_step=1e-3, loss="soft_l1", max_nfev=20)
    return car(found.x)
