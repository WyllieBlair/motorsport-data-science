"""Measure each circuit for the one-stop or two-stop page, and test it on past races.

Writes docs/stops/model.json and results/stops-cases.json, then runs the page's
own code on the cases (stops_backtest.mjs) to write results/one-or-two.csv.
"""

import json
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from pace_history import calendar, measurable
from prerace import CircuitFacts, circuit_facts, season_facts
from run import actual_stops

from racelab import openf1
from racelab.tyres import clean_laps, fit

HERE = Path(__file__).parent
SITE_MODEL = HERE.parents[2] / "docs" / "stops" / "model.json"
NAMES = {"Yas Marina Circuit": "Yas Marina"}
YEARS = [2023, 2024, 2025, 2026]
WEAR = pd.read_csv(HERE.parents[1] / "04-tyres-and-race-pace" / "tyre-wear" / "results" / "races.csv").dropna(subset=["Wear"])


def past(circuit: str, before: int) -> list[int]:
    return [y for y in YEARS if y < before and circuit in calendar(y) and measurable(y, circuit)]


def lap_times(year: int, circuit: str) -> tuple[float, float]:
    """An average car's lap time before fuel burn and tyres, and the change per lap."""
    clean = clean_laps(openf1.race_laps(year, circuit))
    params = fit(clean).params
    levels = [params.get(f"C(Driver)[T.{d}]", 0.0) for d in clean["Driver"].unique()]
    return float(params["Intercept"] + np.mean(levels)), float(params["LapNumber"])


def measure(job: tuple[str, int]) -> tuple[CircuitFacts, tuple[float, float]]:
    circuit, before = job
    years = past(circuit, before)
    return circuit_facts(years, circuit), lap_times(years[-1], circuit)


def wear_spread(before: int) -> float:
    """How much wear at one circuit varies from race to race, as a standard deviation."""
    races = WEAR[WEAR["Year"] < before]
    size = races.groupby("Circuit")["Wear"].transform("size")
    races = races[size > 1]
    left = races["Wear"] - races.groupby("Circuit")["Wear"].transform("mean")
    return float(np.sqrt((left**2).sum() / (len(races) - races["Circuit"].nunique())))


def describe(circuits: list[str], before: int, pool) -> dict:
    found = dict(zip(circuits, pool.map(measure, [(c, before) for c in circuits])))
    season = season_facts({c: facts for c, (facts, _) in found.items()})
    out = {}
    for circuit, (f, (base, fuel)) in found.items():
        races = WEAR[(WEAR["Circuit"] == circuit) & (WEAR["Year"] < before)]
        out[circuit] = {
            "name": NAMES.get(circuit, circuit), "laps": f.laps, "base": round(base, 3), "fuel": round(fuel, 4),
            "offset": {c: round(v, 3) for c, v in f.offset.items()},
            "wear": {c: round(v, 4) for c, v in f.wear.items()}, "maxStint": f.max_stint,
            "pitLoss": round(f.pit_loss, 2), "pitSd": round(f.pit_sd, 2), "lapSd": round(f.lap_sd, 3),
            "passAdvantage": round(float(season.pass_advantage[circuit]), 2),
            "passSpread": round(season.pass_spread, 2),
            "races": [{"year": int(r.Year), "wear": round(r.Wear, 4)} for r in races.itertuples()],
        }
    return {"wearSd": round(wear_spread(before), 4), "safetyCar": round(season.safety_car_rate, 5), "circuits": out}


def winning_time(year: int, circuit: str) -> float | None:
    """Median race time of the finishers on the lead lap, or None after a safety car or red flag."""
    messages = openf1.get("race_control", session_key=openf1.session_key(year, circuit, "Race"))
    if openf1.safety_cars(year, circuit) or openf1.red_flags(messages).any():
        return None
    laps, result = openf1.race_laps(year, circuit), openf1.race_result(year, circuit)
    full = result[result["Finished"] & (result["Laps"] == result["Laps"].max())]["Driver"]
    end = laps.sort_values("LapNumber").groupby("Driver")["Time"].last()
    start = laps.loc[laps["LapNumber"] == 1, "Time"].min() - laps.loc[laps["LapNumber"] == 2, "LapTime"].min()
    time = float((end[end.index.isin(full)] - start).median())
    return time if np.isfinite(time) else None  # Miami 2025 has missing laps


def main() -> None:
    with ProcessPoolExecutor() as pool:
        everywhere = sorted({c for y in YEARS for c in calendar(y) if past(c, max(YEARS) + 1)})
        SITE_MODEL.parent.mkdir(exist_ok=True)
        SITE_MODEL.write_text(json.dumps(describe(everywhere, max(YEARS) + 1, pool), separators=(",", ":")))
        cases = []
        for year in (2025, 2026):
            tested = [race[5:] for suffix in ("", "-other")
                      for race in pd.read_csv(HERE / "results" / f"stops-{year}{suffix}.csv")["Race"]]
            tested = [c for c in tested if past(c, year)]
            model = describe(tested, year, pool)
            for circuit in tested:
                wear = WEAR[(WEAR["Year"] == year) & (WEAR["Circuit"] == circuit)]["Wear"]
                cases.append({"race": f"{year} {circuit}", "actual": actual_stops(year, circuit),
                              "time": winning_time(year, circuit), "wearOnDay": float(wear.iloc[0]) if len(wear) else None,
                              "wearSd": model["wearSd"], "safetyCar": model["safetyCar"], **model["circuits"][circuit]})
    (HERE / "results" / "stops-cases.json").write_text(json.dumps(cases, indent=1, allow_nan=False))
    subprocess.run(["node", str(HERE / "stops_backtest.mjs")], check=True)


if __name__ == "__main__":
    main()
