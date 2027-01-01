"""Estimate sideslip, the angle between where a car points and where it goes, with an extended Kalman filter.

Few race cars carry a sensor for sideslip. They do measure steering, speed, yaw rate
and acceleration. Adding those up gives sideslip for a few seconds, then small errors
pile up. A model of the tyres gives it without drift, but only as well as the tyres
are known. The filter joins the two: the sideways force sensor moves the estimate
on, and the tyre model and the yaw rate sensor pull it back.

`reference` works out the true angle from the simulator's own position and heading.
The filter never sees it. Angles are in radians here and positive when the car
travels to the left of where it points.
"""

from dataclasses import dataclass, fields, replace
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.signal import butter, sosfilt, sosfilt_zi

from racelab import balance, driving
from racelab.garage61 import CACHE
from racelab.laptime import G

WHEELBASE = 2.468  # metres, from the technical data of the 2026 Porsche 911 Cup
FRONT_SHARE = 0.40  # of the weight when parked. Assumed: the maker gives no figure, and the laps cannot show it
INPUTS = ["Speed", "Wheel", "Ahead", "Up"]
SENSORS = ["YawRate", "Side"]
DELAYED = 8.0  # Hz, the cut-off of the filter a car could run live on its force sensors
SLOWEST = 5.0  # m/s. Slip angles divide by speed, so they mean little below this
STATES = ["Sideways", "YawRate", "Slope", "Grip"]
SIGMA95 = 1.96


@dataclass(frozen=True)
class Car:
    """Tyres and geometry, everything per kilogram of car, so its mass is not needed."""
    ratio: float = 15.0  # turns of the steering wheel for one of the front wheels
    centre: float = 0.0  # radians at the front wheels when the steering wheel reads zero
    inertia: float = 1.6  # m2, yaw inertia over mass
    height: float = 0.18  # centre of gravity height over wheelbase
    brake_front: float = 0.6  # share of braking done by the front tyres
    downforce: float = 0.0015  # per metre: times speed squared, it is the extra load in m/s2
    aero_front: float = 0.4  # share of the downforce on the front tyres
    sag: float = 0.1  # how fast grip per unit of load falls as load grows
    stiff_front: float = 20.0
    shape_front: float = 0.95
    grip_front: float = 1.7
    stiff_rear: float = 20.0
    shape_rear: float = 0.95
    grip_rear: float = 1.7


LOWEST = Car(8, -0.02, 0.3, 0.10, 0.5, 0.0, 0.1, 0.0, 4, 0.7, 1, 4, 0.7, 1)
# The shape is held below the best fit for the rear tyres, 1.7. There the force falls once a tyre slides, which gives the
# filter a second answer that suits the sensors just as well, a spin, and it sometimes got stuck in it.
HIGHEST = Car(40, 0.02, 3.5, 0.30, 0.8, 0.006, 0.6, 0.4, 80, 1.5, 4, 80, 1.5, 4)


@dataclass(frozen=True)
class Tuning:
    """How far the filter trusts its model (drift per root second) and its sensors (spread per sample)."""
    sideways: float = 0.41  # m/s2
    turning: float = 0.78  # rad/s2
    slope: float = 0.8  # m/s2, a banked road or a sensor that reads high
    grip: float = 0.02
    yaw_sensor: float = 0.017  # rad/s
    side_sensor: float = 5.0  # m/s2, mostly how wrong the tyre model is, not the sensor


def read(path: Path, seconds: float) -> pd.DataFrame:
    """One lap: the sensors as a car would record them, and the true sideslip from `reference`."""
    table = driving.read(path)
    if table is None:
        raise ValueError(f"{Path(path).name} is not a full lap")
    if missing := set(balance.NEEDED) - set(table):
        raise ValueError(f"{Path(path).name} has no column for {', '.join(sorted(missing))}")
    rate = len(table) / seconds
    return pd.DataFrame({
        "Time": np.arange(len(table)) / rate, "Share": table["LapDistPct"], "Speed": table["Speed"],
        "Wheel": table["SteeringWheelAngle"], "Ahead": table["LongAccel"], "Up": table["VertAccel"],
        "YawRate": table["YawRate"], "Side": table["LatAccel"], "Brake": table["Brake"], "Throttle": table["Throttle"],
        "OnTrack": table["PositionType"] != driving.OFF_TRACK, "True": reference(table, rate)})


def reference(table: pd.DataFrame, rate: float) -> np.ndarray:
    """Sideslip from the direction the position moves in, less the direction the nose points."""
    lat, lon = (np.radians(table[c].to_numpy(float)) for c in ("Lat", "Lon"))
    north = balance.smooth(np.gradient(lat), rate)
    east = balance.smooth(np.gradient(lon) * np.cos(lat.mean()), rate)
    apart = -np.arctan2(east, north) - np.unwrap(table["Yaw"].to_numpy(float))  # bearings grow right, yaw left
    straight = (np.abs(balance.smooth(table["LatAccel"], rate)) < 1) & (table["Speed"] > 20)
    zero = np.angle(np.exp(1j * apart)[straight].mean())
    return np.angle(np.exp(1j * (apart - zero)))


def live(values: np.ndarray, rate: float) -> np.ndarray:
    """Remove vibration using only the past, as a car must."""
    sos = butter(1, DELAYED, fs=rate, output="sos")
    return sosfilt(sos, values, zi=sosfilt_zi(sos) * values[0])[0]


def tyre(slip, load, lengthways, usual, stiff, shape, grip, sag):
    """Sideways force of one axle: a Magic Formula curve, less what braking or driving already uses."""
    most = grip * (load / usual) ** -sag * load
    left = np.sqrt(np.maximum(most**2 - lengthways**2, (0.2 * most) ** 2))
    return left * np.sin(shape * np.arctan(stiff * slip * most / left))


def axles(car: Car, sideways, yaw_rate, speed, wheel, ahead, up, grip=1.0):
    """Sideways force of the front and rear tyres, per kilogram of car."""
    front, rear = (1 - FRONT_SHARE) * WHEELBASE, FRONT_SHARE * WHEELBASE  # metres from the centre of gravity
    steer = wheel / car.ratio + car.centre
    slip_front = steer - np.arctan((sideways + front * yaw_rate) / speed)
    slip_rear = -np.arctan((sideways - rear * yaw_rate) / speed)
    pressed = car.downforce * speed**2  # the vertical sensor feels crests and dips, but not downforce
    load_front = np.maximum(FRONT_SHARE * up + car.aero_front * pressed - car.height * ahead, 1)
    load_rear = np.maximum((1 - FRONT_SHARE) * up + (1 - car.aero_front) * pressed + car.height * ahead, 1)
    braking, pushing = np.minimum(ahead, 0), np.maximum(ahead, 0)
    return (tyre(slip_front, load_front, car.brake_front * braking, FRONT_SHARE * G,
                 car.stiff_front, car.shape_front, car.grip_front * grip, car.sag),
            tyre(slip_rear, load_rear, (1 - car.brake_front) * braking + pushing, (1 - FRONT_SHARE) * G,
                 car.stiff_rear, car.shape_rear, car.grip_rear * grip, car.sag))


def fit(laps: list[pd.DataFrame], shape=lambda car: car) -> Car:
    """Learn the car from laps where the true sideslip is known, as a team would on a test day with the sensor fitted.

    The yaw and sideways sensors give the force at each axle, and the true sideslip
    gives the slip angle behind it, so this is a curve fit and not a filter run. Pass
    `linear` as the shape for the best car with tyres that never run out of grip.
    """
    rows = []
    for lap in laps:
        rate = 1 / (lap["Time"].iloc[1] - lap["Time"].iloc[0])
        calm = {c: balance.smooth(lap[c].to_numpy(float), rate) for c in INPUTS + SENSORS}
        calm["Turning"] = np.gradient(calm["YawRate"]) * rate
        rows.append(pd.DataFrame(calm).assign(Sideways=calm["Speed"] * np.sin(lap["True"]))[
            (lap["Speed"] > SLOWEST) & lap["OnTrack"]].iloc[::5])
    t = pd.concat(rows)
    front, rear = (1 - FRONT_SHARE) * WHEELBASE, FRONT_SHARE * WHEELBASE

    def miss(values: np.ndarray) -> np.ndarray:
        car = shape(Car(*values))
        a, b = axles(car, *(t[c].to_numpy() for c in ("Sideways", "YawRate", "Speed", "Wheel", "Ahead", "Up")))
        return np.concatenate([a - (rear * t["Side"] + car.inertia * t["Turning"]) / WHEELBASE,
                               b - (front * t["Side"] - car.inertia * t["Turning"]) / WHEELBASE])

    start, low, high = (np.array([getattr(c, f.name) for f in fields(Car)]) for c in (Car(), LOWEST, HIGHEST))
    found = least_squares(miss, start, bounds=(low, high), loss="soft_l1", x_scale=high).x
    return shape(Car(*(float(v) for v in found)))


def linear(car: Car) -> Car:
    """The same car with tyres whose force keeps growing with slip, as in the simplest textbook filter."""
    return replace(car, **{f"{part}_{end}": getattr(car, f"{part}_{end}") * by
                           for end in ("front", "rear") for part, by in (("stiff", 1e-3), ("grip", 1e3))})


def run(laps: list[pd.DataFrame], car: Car, tuning: Tuning = Tuning(), correct: bool = True) -> list[pd.DataFrame]:
    """The filter over every lap at once. Each row uses only that moment and the past.

    Returns sideslip with its spread, the other states, and how surprised each sensor
    left the filter. Without `correct` it is the model alone, ignoring both sensors.
    """
    longest = max(map(len, laps))
    steps = np.array([lap["Time"].iloc[1] - lap["Time"].iloc[0] for lap in laps])
    given, seen = [], []
    for lap, step in zip(laps, steps):
        past = {"Speed": lap["Speed"].to_numpy(float), "Wheel": lap["Wheel"].to_numpy(float),
                "Ahead": live(lap["Ahead"].to_numpy(float), 1 / step), "Up": live(lap["Up"].to_numpy(float), 1 / step)}
        pad = (0, longest - len(lap))
        given.append([np.pad(past[c], pad, "edge") for c in INPUTS])
        seen.append([np.pad(lap[c].to_numpy(float), pad, "edge") for c in SENSORS])
    given, seen = np.array(given).transpose(2, 1, 0), np.array(seen).transpose(2, 0, 1)
    given[:, 0] = np.maximum(given[:, 0], SLOWEST)

    n, size = len(laps), len(STATES)
    state = np.zeros((n, size))
    state[:, 1], state[:, 3] = seen[0, :, 0], 1
    spread = np.tile(np.diag([0.5, 0.05, 0.5, 0.15]) ** 2, (n, 1, 1))
    drift = np.array([tuning.sideways, tuning.turning, tuning.slope, tuning.grip]) ** 2 * steps[:, None]
    noise = np.diag([tuning.yaw_sensor, tuning.side_sensor]) ** 2
    nudge = np.array([1e-3, 1e-4, 1e-3, 1e-4])
    # Row 0 is the state itself. The others move one state each way, which gives the slopes that
    # make this an extended filter.
    moved = np.vstack([np.zeros(size), np.diag(nudge), -np.diag(nudge)])[:, None]
    rear = FRONT_SHARE * WHEELBASE
    kept = np.empty((longest, n, 2 * size + 4))

    def slopes(values: np.ndarray) -> np.ndarray:
        return ((values[1:size + 1] - values[size + 1:]) / (2 * nudge[:, None, None])).transpose(1, 2, 0)

    for k in range(longest):
        inputs = given[k]
        speed = inputs[0]
        if k:
            tried = state + moved
            front_force, rear_force = axles(car, tried[..., 0], tried[..., 1], *given[k - 1], tried[..., 3])
            push = seen[k - 1, :, 1] if correct else front_force + rear_force
            ahead = np.stack([
                tried[..., 0] + steps * (push + tried[..., 2] - tried[..., 1] * given[k - 1][0]),
                tried[..., 1] + steps * ((WHEELBASE - rear) * front_force - rear * rear_force) / car.inertia,
                tried[..., 2] * (1 - steps / 5), 1 + (tried[..., 3] - 1) * (1 - steps / 60)], axis=-1)
            change = slopes(ahead)
            state = ahead[0]
            spread = change @ spread @ change.transpose(0, 2, 1)
            spread[:, range(size), range(size)] += drift
        surprise, width = np.zeros((n, 2)), np.ones((n, 2))
        if correct:
            tried = state + moved
            read_out = np.stack([tried[..., 1], sum(axles(car, tried[..., 0], tried[..., 1], *inputs, tried[..., 3]))], -1)
            watch = slopes(read_out)
            surprise = seen[k] - read_out[0]
            total = watch @ spread @ watch.transpose(0, 2, 1) + noise
            gain = np.linalg.solve(total, watch @ spread).transpose(0, 2, 1)
            state = state + (gain @ surprise[..., None])[..., 0]
            state[:, 3] = state[:, 3].clip(0.3, 1.3)
            left = np.eye(size) - gain @ watch
            spread = left @ spread @ left.transpose(0, 2, 1) + gain @ noise @ gain.transpose(0, 2, 1)
            width = np.sqrt(np.einsum("nii->ni", total))
        kept[k] = np.hstack([state, np.sqrt(np.einsum("nii->ni", spread)), surprise, width])
    out = []
    for i, lap in enumerate(laps):
        part = kept[:len(lap), i]
        speed = np.maximum(lap["Speed"].to_numpy(float), SLOWEST)
        out.append(pd.DataFrame({
            "Sideslip": np.arctan(part[:, 0] / speed), "Spread": part[:, size] / speed, "YawRate": part[:, 1],
            "Slope": part[:, 2], "Grip": part[:, 3], "YawSurprise": part[:, 2 * size] / part[:, 2 * size + 2],
            "SideSurprise": part[:, 2 * size + 1] / part[:, 2 * size + 3]}, index=lap.index))
    return out


def adding_up(lap: pd.DataFrame, fade: float = 2.0) -> np.ndarray:
    """Sideslip from the sensors alone: add up the sideways motion, forgetting it over `fade` seconds so that it cannot run away."""
    step = lap["Time"].iloc[1] - lap["Time"].iloc[0]
    speed = np.maximum(lap["Speed"].to_numpy(float), SLOWEST)
    change = lap["Side"].to_numpy(float) - lap["YawRate"].to_numpy(float) * speed
    total = np.empty(len(lap))
    now = 0.0
    for k, value in enumerate(change):
        now = total[k] = now * (1 - step / fade) + value * step
    return np.arctan(total / speed)


def counted(lap: pd.DataFrame) -> np.ndarray:
    """Where the error is counted: on the circuit and in a corner."""
    rate = 1 / (lap["Time"].iloc[1] - lap["Time"].iloc[0])
    return ((lap["Speed"] > SLOWEST) & lap["OnTrack"] & (lap["Time"] > 2)
            & (np.abs(balance.smooth(lap["Side"], rate)) >= balance.CORNERING)).to_numpy()


def score(laps: list[pd.DataFrame], guesses: list[np.ndarray]) -> dict[str, float]:
    """Error in corners, in degrees: root mean square, the value 95% stay within, and the average with its sign."""
    wrong = np.degrees(np.concatenate([(guess - lap["True"].to_numpy())[counted(lap)]
                                       for lap, guess in zip(laps, guesses)]))
    return {"RMS": float(np.sqrt(np.mean(wrong**2))), "P95": float(np.percentile(np.abs(wrong), 95)),
            "Bias": float(wrong.mean())}
