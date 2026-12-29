"""Catch a failing speed sensor by checking it against the engine.

In a given gear, road speed is a fixed multiple of engine speed. That makes one
sensor a check on the other. Each check below looks only at the past, so it could
run live. Alarm levels are set by counting false alarms on healthy cars.
"""

import numpy as np
import pandas as pd

from racelab.openf1 import get, seconds, session_key

LEARN = 2000  # samples, about fifteen minutes of racing, used to learn each car's gear ratios
NEEDED = 200  # settled samples needed in a gear before its ratio is trusted
MIN_GEAR, MIN_RPM = 2, 6000  # below this the clutch may be slipping
BREAK = 1.0  # a longer gap than this, in seconds, restarts the checks
SETTLED = 3  # samples in the same gear, off the brakes, before the engine check is trusted
GEAR_LAG = 2  # samples by which the reported gear can trail a real change
FAST, SLOW, WIDE = 5, 80, 60  # settled samples used by the three engine checks
BIG_GAP = 15  # km/h between speed and engine that counts as a bad sample
QUIET = 60  # seconds: alarms closer together than this count as one
PACE_WINDOW = 200  # samples, about a minute, for judging whether the car is running slowly
SLOW_RUNNING = 0.85  # a typical speed below this share of the car's usual one is slow running
LOW_GEAR = 3  # wheelspin out of slow corners is worst in the gears up to this one
WARM_UP = 120  # seconds before a fault needed to fill the rolling windows

CHECKS = ("Jump", "Frozen", "Gap", "Bias", "Scatter")
METHODS = {
    "Simple limits": ("Jump", "Frozen"),
    "Engine check": ("Gap", "Bias", "Scatter"),
    "Both together": CHECKS,
}
FAULTS = ("Stuck", "Dropout", "Reads 5% low", "Slow drift", "Spikes")


def telemetry(year: int, circuit: str, driver: int) -> pd.DataFrame:
    """Racing telemetry for one car, without samples the source marks as invalid."""
    key = session_key(year, circuit, "Race")
    laps = get("laps", session_key=key)
    laps = laps[laps["driver_number"] == driver]
    start = seconds(laps.loc[laps["lap_number"] >= 2, "date_start"].dropna()).min()
    ends = seconds(laps["date_start"].dropna()) + laps["lap_duration"]
    car = get("car_data", session_key=key, driver_number=driver)
    car = car.assign(Time=seconds(car["date"])).sort_values("Time").drop_duplicates("Time")
    valid = (car["throttle"] <= 100) & (car["brake"] <= 100) & car["Time"].between(start, ends.max())
    car = car[valid & (car["n_gear"] >= MIN_GEAR) & (car["rpm"] >= MIN_RPM)]
    return pd.DataFrame({"Time": car["Time"] - start, "Speed": car["speed"].astype(float),
                         "Rpm": car["rpm"].astype(float), "Gear": car["n_gear"],
                         "Brake": car["brake"] > 0}).reset_index(drop=True)


def settled(car: pd.DataFrame) -> pd.Series:
    """Samples where engine and road speed should agree: no gear change or braking just now."""
    changed = car["Gear"].diff().ne(0) | car["Brake"] | (car["Time"].diff() > BREAK)
    return ~changed.rolling(SETTLED, min_periods=1).max().astype(bool)


def gear_ratios(car: pd.DataFrame, needed: int = NEEDED) -> pd.Series:
    """Road speed per unit of engine speed in each gear, learned at the start of the race.

    Gears without enough samples are left out, so the engine check skips them.
    At many circuits second gear is only used out of slow corners, where
    wheelspin spoils the few samples there are.
    """
    early = car[settled(car)].iloc[:LEARN]
    ratios = (early["Speed"] / early["Rpm"]).groupby(early["Gear"])
    return ratios.median()[ratios.size() >= needed]


def engine_gap(car: pd.DataFrame, ratios: pd.Series) -> pd.Series:
    """Speed minus the speed implied by the engine, where the two should agree.

    The reported gear trails real changes, so a sample is judged once the next
    few gears are known, against whichever of them fits best. The result is
    placed at the time it would be known.
    """
    options = np.column_stack([
        car["Speed"] - car["Rpm"] * car["Gear"].shift(-lag).map(ratios) for lag in range(GEAR_LAG + 1)])
    size = np.where(np.isnan(options), np.inf, np.abs(options))
    best = pd.Series(options[np.arange(len(car)), size.argmin(axis=1)], index=car.index)
    trusted = ~car["Brake"].rolling(SETTLED, min_periods=1).max().astype(bool)
    return best.where(trusted).shift(GEAR_LAG)


def checks(car: pd.DataFrame, ratios: pd.Series) -> pd.DataFrame:
    """The warning signs at every sample. Bigger means more suspicious.

    Jump is the change in speed per second, and Frozen is the time without any
    change. The others compare speed with the engine: Gap over a few seconds,
    Bias over a minute or so, and Scatter as the share of bad samples.
    """
    step = car["Time"].diff()
    same = car["Speed"].diff().eq(0) & (step <= BREAK)
    held = car["Time"] - car["Time"].where(~same).ffill()
    gap = engine_gap(car, ratios).dropna()
    return pd.DataFrame({
        "Jump": (car["Speed"].diff().abs() / step).where(step <= BREAK, 0),
        "Frozen": held,
        "Gap": gap.rolling(FAST).median().abs().reindex(car.index).ffill(),
        "Bias": gap.rolling(SLOW).median().abs().reindex(car.index).ffill(),
        "Scatter": (gap.abs() > BIG_GAP).rolling(WIDE).mean().reindex(car.index).ffill(),
    }).fillna(0.0)


def unusual(car: pd.DataFrame, usual_speed: float) -> pd.Series:
    """Samples where the car is running slowly, or was in a low gear in the last few seconds."""
    slow = car["Speed"].rolling(PACE_WINDOW, min_periods=1).median() < SLOW_RUNNING * usual_speed
    return slow | (car["Gear"] <= LOW_GEAR).rolling(2 * FAST, min_periods=1).max().astype(bool)


def usual_speed(car: pd.DataFrame) -> float:
    """The car's typical speed in the laps used for learning."""
    return float(car.loc[~monitored(car), "Speed"].median())


def monitored(car: pd.DataFrame) -> pd.Series:
    """Samples after the laps used for learning."""
    return settled(car).cumsum() > LEARN


def alarms(times: np.ndarray, raised: np.ndarray) -> np.ndarray:
    """Start times of separate alarms."""
    hits = times[raised]
    return hits[np.diff(hits, prepend=-np.inf) > QUIET]


def false_alarms(healthy: list[tuple[np.ndarray, np.ndarray]], level: float) -> int:
    return sum(len(alarms(times, score > level)) for times, score in healthy)


def alarm_level(healthy: list[tuple[np.ndarray, np.ndarray]], allowed: int) -> float:
    """The lowest level that raises no more than this many false alarms."""
    # Close hits merge into one alarm, so the count can rise again at low levels.
    # Walking down from the top keeps the level on the safe side.
    levels = np.unique(np.concatenate([score for _, score in healthy]))[::-1]
    low, high = 0, 1
    while high < len(levels) and false_alarms(healthy, levels[high]) <= allowed:
        low, high = high, high * 2
    high = min(high, len(levels) - 1)
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if false_alarms(healthy, levels[middle]) <= allowed else (low, middle)
    return float(levels[low])


def calibrate(healthy: list[tuple[pd.DataFrame, pd.DataFrame]], allowed: int) -> dict[str, dict[str, float]]:
    """Alarm levels for every method, each with the same number of false alarms."""
    def scored(score):
        return [(car["Time"].to_numpy(), score(signs).to_numpy()) for car, signs in healthy]

    alone = {c: alarm_level(scored(lambda signs, c=c: signs[c]), allowed) for c in CHECKS}
    levels = {}
    for method, used in METHODS.items():
        shared = alarm_level(scored(lambda signs, used=used: combined(signs, {c: alone[c] for c in used})), allowed)
        levels[method] = {c: alone[c] * shared for c in used}
    return levels


def calibrate_apart(healthy: list[tuple[pd.DataFrame, pd.DataFrame]], odd: list[pd.Series],
                    allowed: int) -> dict[str, tuple[dict, dict]]:
    """Two sets of levels, for usual and unusual running, each with half the false alarms."""
    usual = calibrate([(car[~o], signs[~o]) for (car, signs), o in zip(healthy, odd)], allowed // 2)
    other = calibrate([(car[o], signs[o]) for (car, signs), o in zip(healthy, odd)], allowed - allowed // 2)
    return {method: (usual[method], other[method]) for method in METHODS}


def combined(signs: pd.DataFrame, levels: dict[str, float] | tuple[dict, dict],
             odd: pd.Series | None = None) -> pd.Series:
    """The worst warning sign, as a multiple of its alarm level.

    A pair of levels is for usual and unusual running, and needs to know which samples are odd.
    """
    if isinstance(levels, tuple):
        return combined(signs, levels[0]).where(~odd, combined(signs, levels[1]))
    return (signs[list(levels)] / pd.Series(levels)).max(axis=1)


def add_fault(car: pd.DataFrame, fault: str, start: float, rng: np.random.Generator) -> pd.DataFrame:
    """A copy of the telemetry in which the speed sensor fails at the start time."""
    broken = car["Time"] >= start
    speed, since = car["Speed"].copy(), car["Time"] - start
    if fault == "Stuck":
        speed[broken] = speed[~broken].iloc[-1]
    elif fault == "Dropout":
        speed[broken] = 0
    elif fault == "Reads 5% low":
        speed[broken] = (0.95 * speed[broken]).round()
    elif fault == "Slow drift":
        speed[broken] = (speed + 0.5 * since)[broken].round()  # 0.5 km/h more every second
    elif fault == "Spikes":
        hit = broken & (rng.random(len(car)) < 0.1)
        size = rng.uniform(20, 60, len(car)) * rng.choice([-1, 1], len(car))
        speed[hit] = (speed + size)[hit].round().clip(lower=0)
    else:
        raise ValueError(f"Unknown fault {fault!r}")
    return car.assign(Speed=speed)


def delays(car: pd.DataFrame, fault: str, start: float, levels: dict[str, dict[str, float]],
           rng: np.random.Generator, limit: float, needed: int = NEEDED) -> dict[str, float]:
    """Seconds until each method raises the alarm, or infinity if it takes longer than the limit."""
    ratios = gear_ratios(car, needed)
    near = car["Time"].between(start - WARM_UP, start + limit)
    window = add_fault(car[near], fault, start, rng)
    signs, odd = checks(window, ratios), unusual(window, usual_speed(car))
    after = window["Time"] >= start
    found = {}
    for method, level in levels.items():
        hits = window["Time"][after & (combined(signs, level, odd) > 1)]
        found[method] = float(hits.iloc[0] - start) if len(hits) else np.inf
    return found
