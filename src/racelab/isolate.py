"""Work out which sensor has failed, by letting three of them vouch for each other.

A car's speed can be had three ways: from its speed sensor, from its engine and
gear, and from how far its position moves. A Kalman filter tracks the likely
speed from all three. A bank of further filters each assumes one sensor is
wrong, in one of three ways: off by an amount that changes slowly, giving
nonsense some of the time, or giving nothing but nonsense. Whichever assumption explains the readings best names
the sensor, and that filter never believed it, so its speed can still be used.

Speeds are in metres per second and distances in metres. Every filter looks only
at the past, apart from a wait of GEAR_LAG samples for the reported gear to catch up.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from racelab.openf1 import get, seconds, session_key
from racelab.sensors import GEAR_LAG, SETTLED

SENSORS = ("Speed sensor", "Engine speed", "Position")
WAYS = ("Off by an amount", "Erratic", "Dead")
LEARN = 2000  # settled samples, about fifteen minutes of racing, used to learn how each car's sensors relate
NEEDED = 200  # settled samples needed in a gear before its ratio is trusted
WINDOW = 20  # samples over which distances are compared to find the delay between the two feeds
CRAWL = 85  # km/h, just above the pit lane limit; slower than this, readings can honestly stay the same
MIN_GEAR, MIN_THROTTLE = 3, 60  # below this wheelspin, or a car that is coasting, spoils the comparison
CLOSED = 5  # percent; a throttle below this means the car is slowing
KMH = 3.6
SPEED_NOISE = 0.4  # m/s
BRAKING_NOISE = 1.5  # m/s, because a tiny timing error matters more when speed changes quickly
TYRE, TYRE_TIME = 0.6, 300.0  # m/s and seconds: how far, and over how long, the engine's match to road speed moves
POSITION_NOISE = 3.5  # m, the scatter of single positions along the track
CHANGE, BRAKING_CHANGE = 4.0, 20.0  # m/s per root second, how quickly speed may change
SLACK = 0.7  # m per root second, slow disagreement allowed between summed speed and position
RARE, OFTEN, ALWAYS = 0.01, 0.1, 1.0  # share of readings that are nonsense: healthy, erratic and dead sensors
LATE = 0.02  # share of engine readings where the reported gear is still one behind or ahead
SPREAD = 100.0  # m/s or m, the range that nonsense is spread over
REPEAT = 0.07  # likelihood of an exact repeat from a broken sensor, set low enough that a car at a steady speed is not suspect
TYPICAL = 60.0  # m/s; an error is assumed to grow with speed, and this is where it is quoted
WANDER = np.array([1.0, 1.0, 1.0])  # m/s per root second, how quickly the error of each sensor may change
ALLOWANCE = 0.1  # evidence of a steady error forgiven at every sample, so that one too small to matter never adds up
MARGIN = 0.05  # how much faster than in a car's healthy opening laps evidence must build up to count at all
SURE = 6.0  # how far ahead one sensor's evidence must be of the next before it is named

# One row per sensor and one column per filter: all healthy, then each sensor failing in each of the ways.
OFF = np.hstack([np.zeros((3, 1)), np.eye(3), np.zeros((3, 6))])
NONSENSE = np.hstack([np.full((3, 1), RARE), np.full((3, 3), RARE), RARE + (OFTEN - RARE) * np.eye(3),
                      RARE + (ALWAYS - RARE) * np.eye(3)])


@dataclass
class Car:
    """One car's race: engine and speed samples, and separately timed positions."""

    name: str
    main: pd.DataFrame  # Time, Speed (km/h), Rpm, Gear, Throttle, Brake
    position: pd.DataFrame  # Time, X, Y, Z (m)


@dataclass
class Known:
    """What the opening laps teach about one car."""

    ratios: pd.Series  # road speed (m/s) per unit of engine speed, by gear
    noise: pd.Series  # how far the engine usually is from the speed sensor (m/s), by gear
    lag: float  # seconds by which positions trail speeds
    scale: float  # metres driven per metre of the path through the positions


def recording(year: int, circuit: str, driver: int) -> Car:
    """All telemetry for one car from the start of lap 2 to the flag, without samples marked invalid."""
    key = session_key(year, circuit, "Race")
    laps = get("laps", session_key=key)
    laps = laps[laps["driver_number"] == driver]
    start = seconds(laps.loc[laps["lap_number"] >= 2, "date_start"].dropna()).min()
    end = (seconds(laps["date_start"].dropna()) + laps["lap_duration"]).max()
    main, position = (get(endpoint, session_key=key, driver_number=driver) for endpoint in ("car_data", "location"))
    main, position = (t.assign(Time=seconds(t["date"])).sort_values("Time").drop_duplicates("Time")
                      for t in (main, position))
    main, position = (t[t["Time"].between(start, end)] for t in (main, position))
    main = main[(main["throttle"] <= 100) & (main["brake"] <= 100)]
    # When the feed stalls, whole rows repeat. That is a lost sample, not a new one.
    main = main[(main[["speed", "rpm", "n_gear", "throttle"]].diff() != 0).any(axis=1) | (main["speed"] < CRAWL)]
    return Car(f"{year} {circuit} {driver}",
               pd.DataFrame({"Time": main["Time"] - start, "Speed": main["speed"].astype(float),
                             "Rpm": main["rpm"].astype(float), "Gear": main["n_gear"],
                             "Throttle": main["throttle"], "Brake": main["brake"] > 0}).reset_index(drop=True),
               pd.DataFrame({"Time": position["Time"] - start, "X": position["x"] / 10, "Y": position["y"] / 10,
                             "Z": position["z"] / 10}).reset_index(drop=True))


def path(position: pd.DataFrame) -> np.ndarray:
    """Distance along the straight lines joining the positions."""
    steps = np.sqrt((position[["X", "Y", "Z"]].diff() ** 2).sum(axis=1))
    return steps.cumsum().to_numpy()


def driven(main: pd.DataFrame) -> np.ndarray:
    """Distance covered, from the speed sensor alone."""
    speed, step = main["Speed"] / KMH, main["Time"].diff().fillna(0)
    return ((speed + speed.shift(fill_value=speed.iloc[0])) / 2 * step).cumsum().to_numpy()


def engaged(main: pd.DataFrame) -> pd.Series:
    """Samples where the engine should give the road speed: one steady gear, before and after, and not slowing."""
    gear = main["Gear"]
    same = gear >= MIN_GEAR
    for shift in range(1 - SETTLED, GEAR_LAG + 1):
        same &= gear.shift(-shift) == gear
    return same & ~main["Brake"].rolling(SETTLED, min_periods=1).max().astype(bool) & (main["Throttle"] >= MIN_THROTTLE)


def learned_by(car: Car) -> float:
    """The time at which enough racing has been seen to start watching."""
    count = engaged(car.main).cumsum()
    return float(car.main["Time"][count >= LEARN].iloc[0]) if count.iloc[-1] >= LEARN else np.inf


def learn(car: Car) -> Known:
    until = learned_by(car)
    main, position = car.main[car.main["Time"] <= until], car.position[car.position["Time"] <= until]
    good = main[engaged(main) & (main["Speed"] > 0)]
    ratio = (good["Speed"] / KMH / good["Rpm"]).groupby(good["Gear"])
    ratios = ratio.median()[ratio.size() >= NEEDED]
    gap = (good["Speed"] / KMH - good["Rpm"] * good["Gear"].map(ratios)).abs()
    noise = (gap.groupby(good["Gear"]).median() * 1.48).clip(lower=0.4)[ratios.index]

    along, distance, times = path(position), driven(main), position["Time"].to_numpy()

    def scatter(lag):
        """How much distance and position disagree over a few seconds, while the car is moving."""
        gained = np.interp(times - lag, main["Time"], distance)
        moving = gained[WINDOW:] - gained[:-WINDOW] > 0.2 * (along[WINDOW:] - along[:-WINDOW]).max()
        gap = along - gained
        return np.median(np.abs(gap[WINDOW:] - gap[:-WINDOW])[moving])

    rough = min(np.arange(-3, 3.1, 0.25), key=scatter)
    lag = min(rough + np.arange(-0.25, 0.26, 0.05), key=scatter)
    return Known(ratios, noise, float(lag), float(distance[-1] / along[-1]))


def readings(car: Car, known: Known) -> pd.DataFrame:
    """The three opinions, one row per telemetry sample. An opinion that is missing is left blank.

    Along is the path length at the newest position, and Age how long ago that was.
    """
    main, times = car.main, car.position["Time"].to_numpy() - known.lag
    engine = (main["Rpm"] * main["Gear"].map(known.ratios)).where(engaged(main))
    newest = np.searchsorted(times, main["Time"], side="right") - 1
    fresh = (newest >= 0) & (np.diff(newest, prepend=-1) > 0)
    along = path(car.position) * known.scale
    still = np.diff(along, prepend=-1) == 0
    return pd.DataFrame({
        "SpeedHeld": main["Speed"].diff() == 0, "EngineHeld": main["Rpm"].diff() == 0, "AlongHeld": still[newest],
        "Time": main["Time"], "Speed": main["Speed"] / KMH, "Engine": engine,
        "GearBelow": (main["Rpm"] * (main["Gear"] - 1).map(known.ratios)).where(engaged(main)),
        "GearAbove": (main["Rpm"] * (main["Gear"] + 1).map(known.ratios)).where(engaged(main)),
        "EngineNoise": main["Gear"].map(known.noise),
        "Along": np.where(fresh, along[newest], np.nan),
        "Age": np.where(fresh, main["Time"] - times[newest], np.nan),
        # Some braking is missing from the feed, so a closed throttle counts too.
        "Brake": (main["Brake"] | (main["Throttle"] < CLOSED)).rolling(2, min_periods=1).max().astype(bool)})


def run_filters(runs: list[pd.DataFrame]) -> tuple[np.ndarray, np.ndarray]:
    """Run every filter over many recordings at once.

    Returns the evidence each sample adds for each filter (log likelihood), and
    each filter's speed. Both have axes of recording, sample and filter.
    """
    count, length, filters = len(runs), max(map(len, runs)), OFF.shape[1]

    def padded(column, fill=np.nan):
        table = np.full((count, length), fill, dtype=float)
        for row, run in zip(table, runs):
            row[:len(run)] = run[column]
        return table

    time, brake = padded("Time"), padded("Brake", 0) > 0
    step = np.clip(np.nan_to_num(np.diff(time, axis=1, prepend=time[:, :1])), 0, 5)
    speed, engine, along, age = padded("Speed"), padded("Engine"), padded("Along"), padded("Age")
    held = [padded(column, 0) > 0 for column in ("SpeedHeld", "EngineHeld", "AlongHeld")]
    other_gears = [padded("GearBelow"), padded("GearAbove")]
    speed_noise = np.where(brake, BRAKING_NOISE, SPEED_NOISE) ** 2
    engine_noise = padded("EngineNoise") ** 2
    wander = (OFF * WANDER[:, None] ** 2).sum(axis=0)

    # The state is distance, speed, the size of the assumed error, and the healthy effect of
    # tyre size on the engine's opinion, with its covariance.
    x = np.zeros((4, count, filters))
    p = np.zeros((4, 4, count, filters))
    first = np.nan_to_num(speed[:, 0])[:, None]
    x[1], p[0, 0], p[1, 1] = first, 1e6, 25.0
    p[3, 3] = TYRE ** 2
    evidence, estimate = np.zeros((count, length, filters)), np.zeros((count, length, filters))

    def update(value, held, expected, h, noise, odds, others=()):
        """Weigh one reading, trusting it less the more it looks like nonsense."""
        seen = np.isfinite(value)[:, None]
        ph = np.einsum("jb...,j...->b...", p, h)
        spread = (h * ph).sum(axis=0) + noise[:, None]
        miss = np.where(seen, value[:, None] - expected, 0.0)
        good = (1 - odds) * np.exp(-0.5 * miss ** 2 / spread) / np.sqrt(2 * np.pi * spread)
        bad = odds * np.where(held, REPEAT, 1 / SPREAD)[:, None]
        for other in others:
            far = np.nan_to_num(other[:, None] - expected, nan=np.inf)
            bad = bad + (1 - odds) * LATE / 2 * np.exp(-0.5 * far ** 2 / spread) / np.sqrt(2 * np.pi * spread)
        trust = np.where(seen, good / (good + bad), 0.0)
        gain = ph / spread * trust
        x[:] += gain * miss
        p[:] -= gain[:, None] * ph[None]
        return np.where(seen, np.log(good + bad), 0.0), np.where(seen, 1 - trust, 0.0) * miss ** 2

    for i in range(length):
        dt = step[:, i][:, None]
        grows = np.clip(x[1], 5, None) / TYPICAL
        # Move on: distance grows with speed, plus the error if it is the position that is assumed wrong.
        f = np.stack([np.zeros_like(grows), dt * np.ones(filters), dt * grows * OFF[2], np.zeros_like(grows)])
        x[0] += f[1] * x[1] + f[2] * x[2]
        fp = np.einsum("j...,jb...->b...", f, p)
        ffp = (fp * f).sum(axis=0)
        p[0] += fp
        p[:, 0] += fp
        p[0, 0] += ffp
        change = np.where(brake[:, i], BRAKING_CHANGE, CHANGE)[:, None] ** 2
        p[0, 0] += SLACK ** 2 * dt
        p[1, 1] += change * dt
        p[2, 2] += wander * dt
        fades = np.exp(-dt / TYRE_TIME)
        x[3] *= fades
        p[3] *= fades
        p[:, 3] *= fades
        p[3, 3] += TYRE ** 2 * (1 - fades ** 2)

        one, zero = np.ones((count, filters)), np.zeros((count, filters))
        h = np.stack([zero, one, grows * OFF[0], zero])
        gained, _ = update(speed[:, i], held[0][:, i], (h * x).sum(axis=0), h, speed_noise[:, i], NONSENSE[0])
        h = np.stack([zero, one, grows * OFF[1], grows])
        more, _ = update(engine[:, i], held[1][:, i], (h * x).sum(axis=0), h, np.nan_to_num(engine_noise[:, i], nan=1.0), NONSENSE[1],
                         [gear[:, i] for gear in other_gears])
        gained += more
        h = np.stack([one, -np.nan_to_num(age[:, i])[:, None] * one, zero, zero])
        more, jumped = update(along[:, i], held[2][:, i], (h * x).sum(axis=0), h, np.full(count, POSITION_NOISE ** 2), NONSENSE[2])
        # A bad position shifts the whole path after it, so start again from wherever it now is.
        p[0, 0] += jumped
        evidence[:, i], estimate[:, i] = gained + more, x[1]
    return evidence, estimate


def usual_evidence(evidence: np.ndarray, learning: np.ndarray) -> np.ndarray:
    """How quickly evidence against each sensor builds up in one car's healthy opening laps.

    Some cars and circuits have rougher data than others. Only evidence that builds up faster than
    this counts later. `evidence` is for one recording, and `learning` marks its opening laps.
    """
    against = evidence[learning, 1:] - evidence[learning, :1]
    return np.maximum(against.mean(axis=0) + MARGIN, ALLOWANCE * OFF.any(axis=0)[1:])


def suspicion(evidence: np.ndarray, allowed: np.ndarray, begin: np.ndarray | None = None) -> np.ndarray:
    """How strongly the recent readings point at each sensor failing in each way.

    Evidence adds up while a sensor stays suspect, and is forgotten once the car looks healthy
    again. `allowed` has one row per recording, from `usual_evidence`. `begin` is the sample at
    which each recording starts to be watched. The axes are recording, sample, way and sensor.
    """
    against = evidence[:, :, 1:] - evidence[:, :, :1] - allowed[:, None]
    watched = np.arange(evidence.shape[1]) >= (np.zeros(len(evidence), int) if begin is None else begin)[:, None]
    total, out = np.zeros_like(against[:, 0]), np.zeros_like(against)
    for i in range(against.shape[1]):
        total = np.maximum(total + against[:, i], 0) * watched[:, i, None]
        out[:, i] = total
    return out.reshape(*out.shape[:2], len(WAYS), len(SENSORS))


@dataclass
class Verdict:
    """What the filters said after a fault, with times in seconds since it began."""

    alarm: float  # when something was known to be wrong, or infinity
    named: float  # when a sensor was named, or infinity
    sensor: str  # the sensor that was named
    way: str  # how it seemed to be failing
    error: float  # typical error of the filter's speed from then on (km/h)


def judge(run: pd.DataFrame, suspects: np.ndarray, speeds: np.ndarray, start: float, level: float,
          true_speed: np.ndarray, alarm: float | None = None) -> Verdict:
    """The alarm, and the sensor it names, in one recording that breaks at the start time.

    Naming waits until one sensor is well ahead of the other two. Give the time of another method's
    alarm, or infinity if it had none, to use that and only have the filters name the sensor.
    """
    length, time = len(run), run["Time"].to_numpy()
    known = np.append(time[GEAR_LAG:], [time[-1]] * GEAR_LAG)  # each sample waits for the gears after it
    worst = suspects[:length].max(axis=1)
    order = np.sort(worst, axis=1)
    raised = (time >= start) & (order[:, -1] > level) if alarm is None else known >= alarm
    clear = np.flatnonzero(raised & (order[:, -1] - order[:, -2] > SURE))
    alarm = float(known[raised][0] - start) if raised.any() else np.inf
    if not len(clear):
        return Verdict(alarm, np.inf, "", "", np.nan)
    at = clear[0]
    way, sensor = np.unravel_index(suspects[at].argmax(), suspects[at].shape)
    # From here on, use the speed from the filter that expects this failure.
    chosen = 1 + suspects[at:length].reshape(length - at, len(WAYS), -1)[:, :, sensor].argmax(axis=1) * len(SENSORS) + sensor
    error = np.abs(np.take_along_axis(speeds[at:length], chosen[:, None], axis=1)[:, 0] - true_speed[at:length])
    return Verdict(alarm, float(known[at] - start), SENSORS[sensor], WAYS[way], float(np.median(error) * KMH))


FAULTS = {
    "Speed sensor": ("Stuck", "Dropout", "Reads low", "Slow drift", "Spikes"),
    "Engine speed": ("Stuck", "Dropout", "Reads low", "Slow drift", "Spikes"),
    "Position": ("Stuck", "Dropout", "Slow drift", "Spikes"),
}


def add_fault(car: Car, sensor: str, fault: str, start: float, rng: np.random.Generator,
              share: float = 0.05) -> Car:
    """A copy of the recording in which one sensor fails at the start time.

    `share` is how low a sensor that reads low is.

    The engine faults are the same size as the speed ones: 0.5 km/h a second and 20 to 60 km/h,
    at a typical speed of 216 km/h. A position drifts by 3 metres a second in one direction.
    """
    table = car.position if sensor == "Position" else car.main
    columns = {"Speed sensor": ["Speed"], "Engine speed": ["Rpm"], "Position": ["X", "Y", "Z"]}[sensor]
    broken, since = (table["Time"] >= start).to_numpy(), (table["Time"] - start).to_numpy()[:, None]
    good = table[columns].to_numpy()
    if fault == "Stuck":
        bad = np.broadcast_to(good[~broken][-1], good.shape)
    elif fault == "Dropout":
        bad = np.zeros_like(good)
    elif fault == "Reads low" and sensor != "Position":
        bad = (1 - share) * good
    elif fault == "Slow drift":
        angle = rng.uniform(0, 2 * np.pi)
        bad = {"Speed sensor": good + 0.5 * since, "Engine speed": good * (1 + 0.5 / (TYPICAL * KMH) * since),
               "Position": good + 3 * since * np.array([np.cos(angle), np.sin(angle), 0])}[sensor]
    elif fault == "Spikes":
        hit, side = rng.random(len(table)) < 0.1, rng.choice([-1, 1], len(table))
        size, angle = rng.uniform(20, 60, len(table)), rng.uniform(0, 2 * np.pi, len(table))
        bad = {"Speed sensor": good + (size * side)[:, None],
               "Engine speed": good * (1 + size * side / (TYPICAL * KMH))[:, None],
               "Position": good + size[:, None] * np.column_stack([np.cos(angle), np.sin(angle), 0 * angle])}[sensor]
        bad = np.where(hit[:, None], bad, good)
    else:
        raise ValueError(f"Unknown fault {fault!r} for the {sensor.lower()}")
    bad = np.where(broken[:, None], bad if sensor == "Position" else np.clip(np.round(bad), 0, None), good)
    changed = table.assign(**dict(zip(columns, bad.T)))
    return Car(car.name, car.main, changed) if sensor == "Position" else Car(car.name, changed, car.position)
