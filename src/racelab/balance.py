"""How a car balances its grip between front and rear tyres, from iRacing telemetry.

A car driven gently round a bend needs a steering angle set by how tight the bend
is. Near the limit the tyres slip, and the driver needs more steering if the front
tyres slip most (understeer) or less if the rear ones do (oversteer). The
difference is called extra steering here, in degrees at the steering wheel.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import butter, sosfiltfilt

from racelab import driving
from racelab.laptime import G

NEEDED = ["LatAccel", "LongAccel", "VertAccel", "YawRate", "Yaw", "Lat", "Lon", "PositionType"]
CUTOFF = 3.0  # Hz. Slower than kerb strikes and engine shake, quicker than a turn of the wheel
GENTLE = (2.0, 9.0)  # m/s2 of cornering in which the tyres hardly slip
CORNERING = 6.0  # m/s2 of cornering that counts as being in a corner
STEADY = 0.15  # rad/s2 of yaw acceleration below which the car is settled
PEDAL = 0.05
PHASES = ["Braking", "Off the pedals", "Part throttle", "Full throttle"]
ROUTINE = 0.98  # the share of samples that define what the car can regularly do


def smooth(values: np.ndarray, rate: float) -> np.ndarray:
    """Remove vibration without moving anything in time."""
    return sosfiltfilt(butter(2, CUTOFF, fs=rate, output="sos"), values)


def prepare(path: Path, seconds: float | None = None) -> pd.DataFrame:
    """One lap with smoothed forces, the grip in use and the phase of each sample.

    The accelerometers feel gravity, so sideways and lengthways readings are what
    the tyres and the air do to the car, whatever the slope. Grip is that force over
    the vertical one, which allows for crests, dips and banking but not downforce.
    """
    table = driving.read(path)
    if table is None:
        raise ValueError(f"{Path(path).name} is not a full lap")
    if missing := set(NEEDED) - set(table):
        raise ValueError(f"{Path(path).name} has no column for {', '.join(sorted(missing))}")
    rate = len(table) / seconds if seconds else driving.sample_rate(table)
    side, ahead, up, yaw, wheel = (smooth(table[c].to_numpy(float), rate) for c in (
        "LatAccel", "LongAccel", "VertAccel", "YawRate", "SteeringWheelAngle"))
    speed = table["Speed"].to_numpy(float)
    out = pd.DataFrame({
        "Speed": speed, "Side": side / G, "Ahead": ahead / G, "Grip": np.hypot(side, ahead) / up,
        "Bend": yaw / speed, "Wheel": wheel, "Turning": np.gradient(yaw) * rate, "Way": np.sign(side),
        "Brake": table["Brake"], "Throttle": table["Throttle"], "OnTrack": table["PositionType"] != driving.OFF_TRACK,
        "Sideslip": sideslip(table, side, rate),
    })
    turning, brake, throttle = np.abs(side) >= CORNERING, table["Brake"] > PEDAL, table["Throttle"]
    out["Phase"] = np.select([turning & brake, turning & (throttle < 0.2), turning & (throttle < 0.95), turning],
                             PHASES, "")
    return out


def sideslip(table: pd.DataFrame, side: np.ndarray, rate: float) -> np.ndarray:
    """Degrees the nose points into the turn, away from where the car is really going."""
    lat, lon = np.radians(table["Lat"].to_numpy(float)), np.radians(table["Lon"].to_numpy(float))
    north = smooth(np.gradient(lat), rate)
    east = smooth(np.gradient(lon) * np.cos(lat.mean()), rate)
    apart = np.arctan2(east, north) + np.unwrap(table["Yaw"].to_numpy(float))  # yaw grows to the left, bearings right
    straight = np.abs(side) < 1
    zero = np.angle(np.exp(1j * apart)[straight].mean())
    return np.degrees(np.angle(np.exp(1j * (apart - zero)))) * np.sign(side)


def gentle_steering(laps: list[pd.DataFrame]) -> tuple[float, float]:
    """Steering wheel radians needed per unit of bend (1/m) when driven gently, and on a straight."""
    every = pd.concat(laps)
    calm = every[every["OnTrack"] & (every["Turning"].abs() < STEADY) & (every["Ahead"].abs() < 0.4)
                 & (every["Side"].abs() * G).between(*GENTLE)]
    if len(calm) < 200:
        raise ValueError("Not enough gentle cornering to learn the steering")
    slope, straight = np.polyfit(calm["Bend"], calm["Wheel"], 1)
    return float(slope), float(straight)


def extra_steering(lap: pd.DataFrame, slope: float, straight: float) -> np.ndarray:
    """Degrees of steering wheel beyond what the bend needs: positive is understeer, negative oversteer."""
    return np.degrees(lap["Wheel"] - straight - slope * lap["Bend"]) * lap["Way"]


def limit(laps: pd.DataFrame, edges: np.ndarray) -> np.ndarray:
    """The grip the driver regularly reaches in each band of speed."""
    band = np.digitize(laps["Speed"], edges)
    return np.array([laps["Grip"][band == i].quantile(ROUTINE) for i in range(1, len(edges))])
