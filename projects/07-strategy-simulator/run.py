"""Backtest the simulator on 2024 races using only pre-race information.

Writes tables to results/ and the data behind the interactive page in docs/.
"""

import json
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from prerace import circuit_facts, race_model, season_facts

from racelab import openf1
from racelab.strategy import candidates, clean_air_time, simulate

PAST, TARGET = 2023, 2024
# Circuits raced in the dry in both years, chosen before looking at any result.
CIRCUITS = ["Sakhir", "Jeddah", "Suzuka", "Catalunya", "Spielberg", "Hungaroring",
            "Monza", "Austin", "Mexico City", "Yas Marina Circuit"]
PASS_OPTIONS = [0.2, 0.5, 0.8, 1.1, 1.4, 1.7]
RUNS = 1000
RIVAL_MARGIN = 10  # rivals use any plan within this many seconds of the quickest

HERE = Path(__file__).parent
SITE_DATA = HERE.parents[1] / "docs" / "simulator" / "data.json"


def rival_plans(model):
    plans = candidates(model)
    best = clean_air_time(model, plans[0])
    return [p for p in plans if clean_air_time(model, p) <= best + RIVAL_MARGIN]


def score(year: int, circuit: str, model, positions: np.ndarray) -> pd.DataFrame:
    """Predicted and actual order among the cars that finished."""
    result = openf1.race_result(year, circuit)
    result = result[result["Finished"]].sort_values("Position")
    columns = [model.drivers.index(d) for d in result["Driver"] if d in model.drivers]
    ranks = positions[:, columns].argsort(axis=1).argsort(axis=1) + 1
    grid = np.array(columns).argsort().argsort() + 1
    low, high = np.percentile(ranks, [10, 90], axis=0)
    actual = np.arange(1, len(columns) + 1)
    return pd.DataFrame({
        "Race": f"{year} {circuit}", "Driver": [model.drivers[c] for c in columns],
        "Actual": actual, "Predicted": ranks.mean(axis=0).argsort().argsort() + 1,
        "Grid": grid, "InRange": (actual >= low) & (actual <= high),
    })


def calibration_error(job) -> float:
    circuit, model = job
    table = score(PAST, circuit, model, simulate(model, rival_plans(model), RUNS))
    return float((table["Predicted"] - table["Actual"]).abs().mean())


def study(job):
    """Backtest one race, then compare every plan for every driver."""
    circuit, model = job
    rivals = rival_plans(model)
    table = score(TARGET, circuit, model, simulate(model, rivals, RUNS))
    plans = candidates(model)[:6]
    counts = {
        driver: [np.bincount(simulate(model, rivals, RUNS, focus=(driver, plan))[:, i],
                             minlength=len(model.drivers) + 1)[1:].tolist() for plan in plans]
        for i, driver in enumerate(model.drivers)
    }
    return circuit, table, plans, counts


def actual_stops(circuit: str) -> int:
    """Most common number of stops among the top ten finishers."""
    laps = openf1.race_laps(TARGET, circuit)
    top = openf1.race_result(TARGET, circuit).nsmallest(10, "Position")["Driver"]
    return int((laps[laps["Driver"].isin(top)].groupby("Driver")["Stint"].nunique() - 1).mode()[0])


def main() -> None:
    facts = {c: circuit_facts(PAST, c) for c in CIRCUITS}
    season = season_facts(PAST, facts)
    print(season)

    with ProcessPoolExecutor() as pool:
        # Overtaking difficulty is not measured directly: pick the value that best fits 2023.
        jobs = [(c, race_model(PAST, c, facts[c], season, p)) for p, c in product(PASS_OPTIONS, CIRCUITS)]
        errors = np.reshape(list(pool.map(calibration_error, jobs)), (len(PASS_OPTIONS), -1)).mean(axis=1)
        best = PASS_OPTIONS[int(errors.argmin())]
        print("Pass advantage:", dict(zip(PASS_OPTIONS, errors.round(3).tolist())), "->", best)
        jobs = [(c, race_model(TARGET, c, facts[c], season, best)) for c in CIRCUITS]
        studies = list(pool.map(study, jobs))

    tables, strategy, site = [], [], []
    for circuit, table, plans, counts in studies:
        tables.append(table)
        places = np.arange(1, len(counts) + 1)
        # The plan with the best average finish across the front ten on the grid.
        front = list(counts)[:10]
        average = [np.mean([np.dot(counts[d][i], places) / RUNS for d in front]) for i in range(len(plans))]
        pick = plans[int(np.argmin(average))]
        strategy.append({"Race": f"{TARGET} {circuit}", "Pick": str(pick), "PickStops": len(pick.stops),
                         "ActualStops": actual_stops(circuit)})
        site.append({"race": f"{TARGET} {circuit}", "laps": facts[circuit].laps,
                     "plans": [{"tyres": p.compounds, "stops": p.stops} for p in plans],
                     "drivers": [{"name": d, "counts": c} for d, c in counts.items()],
                     "result": dict(zip(table["Driver"], table["Actual"].tolist()))})

    table = pd.concat(tables, ignore_index=True)
    summary = table.assign(
        Model=(table["Predicted"] - table["Actual"]).abs(),
        GridOrder=(table["Grid"] - table["Actual"]).abs(),
    ).groupby("Race", sort=False)[["Model", "GridOrder", "InRange"]].mean()
    summary.loc["All races"] = summary.mean()
    results = HERE / "results"
    results.mkdir(exist_ok=True)
    summary.round(3).to_csv(results / "backtest.csv")
    strategy = pd.DataFrame(strategy)
    strategy.to_csv(results / "strategy.csv", index=False)
    SITE_DATA.parent.mkdir(parents=True, exist_ok=True)
    SITE_DATA.write_text(json.dumps({"runs": RUNS, "races": site}, separators=(",", ":")))
    print(summary.round(3).to_string(), strategy.to_string(index=False), sep="\n\n")


if __name__ == "__main__":
    main()
