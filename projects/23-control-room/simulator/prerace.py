"""Build a race model from what was known before the race.

Tyre wear, pit loss, overtaking and car behaviour come from earlier years' races
at the same circuit. Driver pace and the grid come from qualifying that weekend.
"""

from dataclasses import dataclass

import pandas as pd

from racelab import openf1
from racelab.strategy import RaceModel
from racelab.overtaking import chances, fit_difficulty
from racelab.tyres import (
    DROP_LAPS, DRY, clean_laps, drop_rate, fit_races, late_drop, stint_table, typical_life,
)


@dataclass(frozen=True)
class CircuitFacts:
    """Measured from past races at one circuit."""

    years: list[int]  # the races it was measured from
    laps: int
    offset: dict[str, float]
    wear: dict[str, float]
    max_stint: dict[str, int]
    pit_loss: float
    pit_sd: float
    lap_sd: float
    drop_onset: dict[str, float]  # tyre age at which grip starts to fall away
    late: pd.DataFrame  # laps just before a stop, against the steady trend
    chances: pd.DataFrame  # chances to overtake
    pace: pd.DataFrame  # Driver, RacePace and QualiPace, seconds slower than average


@dataclass(frozen=True)
class SeasonFacts:
    """Pooled over all the past races."""

    pace_slope: float  # race pace gap per second of qualifying gap
    pace_sd: float
    safety_car_rate: float
    retirement_rate: float
    drop_rate: float  # extra seconds lost per lap after the onset
    pass_advantage: pd.Series  # pace advantage for a 50% chance of passing, by circuit
    pass_spread: float


def robust_sd(values: pd.Series) -> float:
    return float(1.4826 * (values - values.median()).abs().median())


def pit_losses(raw: pd.DataFrame) -> pd.Series:
    """Time lost over the in lap and out lap, against the driver's median lap."""
    raw = raw.sort_values(["Driver", "LapNumber"])
    normal = raw[~raw["PitIn"] & ~raw["PitOut"]].groupby("Driver")["LapTime"].median()
    following = raw.groupby("Driver")[["LapTime", "PitOut", "Green"]].shift(-1)
    ok = raw["NewTyres"] & raw["Green"] & following["PitOut"].eq(True) & following["Green"].eq(True)
    return (raw["LapTime"] + following["LapTime"] - 2 * raw["Driver"].map(normal))[ok].dropna()


def circuit_facts(years: list[int], circuit: str) -> CircuitFacts:
    races = [openf1.race_laps(year, circuit) for year in years]
    cleaned = [clean_laps(raw) for raw in races]
    clean = pd.concat(cleaned, ignore_index=True)
    result = fit_races(clean)
    params = result.params
    used = [c for c in DRY if c in set(clean["Compound"])]
    offset = {c: float(params.get(f"C(Compound)[T.{c}]", 0.0)) for c in used}
    wear = {c: float(params[f"C(Compound)[{c}]:TyreLife"]) for c in used}
    losses = pd.concat([pit_losses(raw) for raw in races])

    paces, passing = [], []
    for year, raw, laps in zip(years, races, cleaned):
        entry = f"{laps['Race'].iloc[0]} " if len(years) > 1 else ""
        drivers = sorted(laps["Driver"].unique())
        race_pace = pd.Series({d: params.get(f"C(Driver)[T.{entry}{d}]", 0.0) for d in drivers})
        speed = (raw["Driver"].map(race_pace) + raw["Compound"].map(offset)
                 + raw["Compound"].map(wear) * raw["TyreLife"])
        passing.append(chances(raw, speed))
        quali = openf1.qualifying(year, circuit).set_index("Driver")["QualiGap"]
        quali = quali.reindex(drivers) * laps["LapTime"].median()
        pace = pd.DataFrame({"RacePace": race_pace, "QualiPace": quali}).dropna()
        paces.append((pace - pace.mean()).rename_axis("Driver").reset_index())

    stints = pd.concat([stint_table(raw) for raw in races], ignore_index=True)
    life = {c: typical_life(s["Age"], s["Chosen"]) for c, s in stints.groupby("Compound")}
    return CircuitFacts(
        years=years,
        laps=max(int(raw["LapNumber"].max()) for raw in races),
        offset=offset,
        # Tyres do not get quicker with age: a negative estimate is noise.
        wear={c: max(w, 0.0) for c, w in wear.items()},
        max_stint={c: int(clean.loc[clean["Compound"] == c, "TyreLife"].max()) for c in used},
        pit_loss=float(losses.median()),
        pit_sd=robust_sd(losses),
        lap_sd=robust_sd(result.resid),
        drop_onset={c: life[c] - DROP_LAPS - 1 for c in used if c in life},
        late=late_drop(clean, stints),
        chances=pd.concat(passing, ignore_index=True),
        pace=pd.concat(paces, ignore_index=True),
    )


def season_facts(facts: dict[str, CircuitFacts]) -> SeasonFacts:
    pace = pd.concat([f.pace for f in facts.values()])
    slope = (pace["RacePace"] * pace["QualiPace"]).sum() / (pace["QualiPace"] ** 2).sum()
    races = [(year, circuit) for circuit, f in facts.items() for year in f.years]
    laps = sum(int(openf1.race_laps(*race)["LapNumber"].max()) for race in races)
    results = pd.concat([openf1.race_result(*race) for race in races])
    advantage, spread = fit_difficulty(
        pd.concat([f.chances.assign(Circuit=c) for c, f in facts.items()], ignore_index=True))
    return SeasonFacts(
        pace_slope=float(slope),
        pace_sd=robust_sd(pace["RacePace"] - slope * pace["QualiPace"]),
        safety_car_rate=sum(openf1.safety_cars(*race) for race in races) / laps,
        retirement_rate=float((~results["Finished"]).sum() / results["Laps"].sum()),
        drop_rate=drop_rate(pd.concat([f.late for f in facts.values()])),
        pass_advantage=advantage,
        pass_spread=spread,
    )


def race_model(
    year: int, circuit: str, facts: CircuitFacts, season: SeasonFacts,
    pass_advantage: float | None = None, drop: bool = True, form: tuple[pd.Series, float] | None = None,
) -> RaceModel:
    """`pass_advantage` replaces the measured overtaking with one value and the
    default spread. Without `drop`, tyres wear steadily, as in the first version.
    `form` replaces pace from qualifying alone: each driver's expected pace and its
    spread, as fractions of a lap.
    """
    grid = openf1.qualifying(year, circuit)
    base = openf1.get("session_result", session_key=openf1.session_key(year, circuit, "Qualifying"))
    pole = min(t for times in base["duration"] if isinstance(times, list) for t in times if t)
    # No representative lap says little about the car, so assume average pace.
    gap = grid["QualiGap"].fillna(grid["QualiGap"].median()) * pole
    pace, spread = season.pace_slope * (gap - gap.min()), season.pace_sd
    if form is not None:
        expected = grid["Driver"].map(form[0])
        pace, spread = pole * (expected - expected.min()), pole * form[1]
    overtaking = {"pass_advantage": pass_advantage}
    if pass_advantage is None:
        overtaking = {"pass_advantage": float(season.pass_advantage[circuit]), "pass_spread": season.pass_spread}
    late = {"drop_rate": season.drop_rate, "drop_onset": facts.drop_onset} if drop else {}
    return RaceModel(
        laps=facts.laps, drivers=tuple(grid["Driver"]),
        pace=pace.to_numpy(),
        pace_sd=spread, lap_sd=facts.lap_sd,
        offset=facts.offset, wear=facts.wear, max_stint=facts.max_stint,
        pit_loss=facts.pit_loss, pit_sd=facts.pit_sd,
        safety_car_rate=season.safety_car_rate, retirement_rate=season.retirement_rate,
        **overtaking, **late,
    )
