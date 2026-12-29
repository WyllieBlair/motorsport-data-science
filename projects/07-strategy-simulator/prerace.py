"""Build a race model from what was known before the race.

Tyre wear, pit loss and car behaviour come from the previous year's race at the
same circuit. Driver pace and the grid come from qualifying that weekend.
"""

from dataclasses import dataclass

import pandas as pd

from racelab import openf1
from racelab.strategy import RaceModel
from racelab.tyres import DRY, clean_laps, fit


@dataclass(frozen=True)
class CircuitFacts:
    """Measured from one past race."""

    laps: int
    offset: dict[str, float]
    wear: dict[str, float]
    max_stint: dict[str, int]
    pit_loss: float
    pit_sd: float
    lap_sd: float
    pace: pd.DataFrame  # Driver, RacePace and QualiPace, seconds slower than average


@dataclass(frozen=True)
class SeasonFacts:
    """Pooled over all the past races."""

    pace_slope: float  # race pace gap per second of qualifying gap
    pace_sd: float
    safety_car_rate: float
    retirement_rate: float


def robust_sd(values: pd.Series) -> float:
    return float(1.4826 * (values - values.median()).abs().median())


def pit_losses(raw: pd.DataFrame) -> pd.Series:
    """Time lost over the in lap and out lap, against the driver's median lap."""
    raw = raw.sort_values(["Driver", "LapNumber"])
    normal = raw[~raw["PitIn"] & ~raw["PitOut"]].groupby("Driver")["LapTime"].median()
    following = raw.groupby("Driver")[["LapTime", "PitOut", "Green"]].shift(-1)
    ok = raw["PitIn"] & raw["Green"] & following["PitOut"].eq(True) & following["Green"].eq(True)
    return (raw["LapTime"] + following["LapTime"] - 2 * raw["Driver"].map(normal))[ok].dropna()


def circuit_facts(year: int, circuit: str) -> CircuitFacts:
    raw = openf1.race_laps(year, circuit)
    clean = clean_laps(raw)
    result = fit(clean)
    params = result.params
    used = [c for c in DRY if c in set(clean["Compound"])]
    losses = pit_losses(raw)

    drivers = sorted(clean["Driver"].unique())
    race_pace = pd.Series({d: params.get(f"C(Driver)[T.{d}]", 0.0) for d in drivers})
    quali = openf1.qualifying(year, circuit).set_index("Driver")["QualiGap"]
    quali = quali.reindex(drivers) * clean["LapTime"].median()
    pace = pd.DataFrame({"RacePace": race_pace, "QualiPace": quali}).dropna()
    pace = (pace - pace.mean()).rename_axis("Driver").reset_index()

    return CircuitFacts(
        laps=int(raw["LapNumber"].max()),
        offset={c: float(params.get(f"C(Compound)[T.{c}]", 0.0)) for c in used},
        # Tyres do not get quicker with age: a negative estimate is noise.
        wear={c: max(float(params[f"C(Compound)[{c}]:TyreLife"]), 0.0) for c in used},
        max_stint={c: int(clean.loc[clean["Compound"] == c, "TyreLife"].max()) for c in used},
        pit_loss=float(losses.median()),
        pit_sd=robust_sd(losses),
        lap_sd=robust_sd(result.resid),
        pace=pace,
    )


def season_facts(year: int, facts: dict[str, CircuitFacts]) -> SeasonFacts:
    pace = pd.concat([f.pace for f in facts.values()])
    slope = (pace["RacePace"] * pace["QualiPace"]).sum() / (pace["QualiPace"] ** 2).sum()
    laps = sum(f.laps for f in facts.values())
    results = pd.concat([openf1.race_result(year, c) for c in facts])
    return SeasonFacts(
        pace_slope=float(slope),
        pace_sd=robust_sd(pace["RacePace"] - slope * pace["QualiPace"]),
        safety_car_rate=sum(openf1.safety_cars(year, c) for c in facts) / laps,
        retirement_rate=float((~results["Finished"]).sum() / results["Laps"].sum()),
    )


def race_model(
    year: int, circuit: str, facts: CircuitFacts, season: SeasonFacts, pass_advantage: float
) -> RaceModel:
    grid = openf1.qualifying(year, circuit)
    base = openf1.get("session_result", session_key=openf1.session_key(year, circuit, "Qualifying"))
    pole = min(t for times in base["duration"] if isinstance(times, list) for t in times if t)
    # No representative lap says little about the car, so assume average pace.
    gap = grid["QualiGap"].fillna(grid["QualiGap"].median()) * pole
    return RaceModel(
        laps=facts.laps, drivers=tuple(grid["Driver"]),
        pace=(season.pace_slope * (gap - gap.min())).to_numpy(),
        pace_sd=season.pace_sd, lap_sd=facts.lap_sd,
        offset=facts.offset, wear=facts.wear, max_stint=facts.max_stint,
        pit_loss=facts.pit_loss, pit_sd=facts.pit_sd, pass_advantage=pass_advantage,
        safety_car_rate=season.safety_car_rate, retirement_rate=season.retirement_rate,
    )
