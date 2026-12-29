"""Backtest the simulator, old version against new, using only pre-race information.

Usage: python run.py [--target 2024 2025 2026] [--circuits main other]

The past is every season from 2023 up to the target. Writes tables to results/
and, for the seasons in SITE_YEARS, the data behind the interactive page in docs/.
"""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from pace_history import calendar, is_dry, measurable, pace_history
from prerace import circuit_facts, race_model, season_facts

from racelab import openf1
from racelab.form import fit_form, predict
from racelab.strategy import candidates, clean_air_time, simulate

FIRST = 2023
SITE_YEARS = [2025, 2026]
# Circuits raced in the dry in 2023 and 2024, chosen before looking at any result.
CIRCUITS = ["Sakhir", "Jeddah", "Suzuka", "Catalunya", "Spielberg", "Hungaroring",
            "Monza", "Austin", "Mexico City", "Yas Marina Circuit"]
# Tyre rules that force the stops, so there is no strategy to predict.
FORCED = {(2025, "Lusail"), (2025, "Monte Carlo")}
NO_DATA = {2026: {"Sakhir", "Jeddah"}}  # races OpenF1 lists but has no timing for
PASS_OPTIONS = [0.2, 0.5, 0.8, 1.1, 1.4, 1.7]  # tried by the old version
RUNS = 1000
SITE_VERSION = "Recent form"  # chosen after its test on the other circuits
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


def order_error(job) -> float:
    year, circuit, model = job
    table = score(year, circuit, model, simulate(model, rival_plans(model), RUNS))
    return float((table["Predicted"] - table["Actual"]).abs().mean())


def study(job):
    """Backtest one race and compare every plan, for the front ten or for every driver."""
    year, circuit, model, everyone = job
    rivals = rival_plans(model)
    table = score(year, circuit, model, simulate(model, rivals, RUNS))
    plans = candidates(model)[:6]
    drivers = model.drivers if everyone else model.drivers[:10]
    counts = {
        driver: [np.bincount(simulate(model, rivals, RUNS, focus=(driver, plan))[:, i],
                             minlength=len(model.drivers) + 1)[1:].tolist() for plan in plans]
        for i, driver in enumerate(drivers)
    }
    # The plan with the best average finish across the front ten on the grid.
    places = np.arange(1, len(model.drivers) + 1)
    average = np.mean([np.array(counts[d]) @ places / RUNS for d in model.drivers[:10]], axis=0)
    return table, plans, counts, plans[int(average.argmin())]


def actual_stops(year: int, circuit: str) -> int:
    """Most common number of stops among the top ten finishers.

    Tyres changed while the race was stopped by a red flag do not count, nor do
    stints that only continue the one before, which OpenF1 adds when a race
    finishes behind the safety car.
    """
    laps = openf1.race_laps(year, circuit)
    messages = openf1.get("race_control", session_key=openf1.session_key(year, circuit, "Race"))
    red = messages.loc[messages["flag"] == "RED", "lap_number"]
    top = openf1.race_result(year, circuit).nsmallest(10, "Position")["Driver"]
    laps = laps[laps["Driver"].isin(top)].sort_values(["Driver", "LapNumber"])
    after = laps.groupby("Driver")[["Stint", "Compound", "TyreLife"]].shift(-1)
    same_tyre = (after["Compound"] == laps["Compound"]) & (after["TyreLife"] == laps["TyreLife"] + 1)
    ends = laps[after["Stint"].notna() & (after["Stint"] != laps["Stint"]) & ~same_tyre]
    ends = ends[[not any(abs(end - lap) <= 1 for lap in red) for end in ends["LapNumber"]]]
    return int(ends.groupby("Driver").size().reindex(top, fill_value=0).mode()[0])


def other_circuits(target: int) -> list[str]:
    """Dry races away from the main ten, where an earlier race could be measured."""
    return [c for c in calendar(target) if c not in CIRCUITS and (target, c) not in FORCED
            and is_dry(target, c) and past_years(target, c)]


def past_years(target: int, circuit: str) -> list[int]:
    return [y for y in range(FIRST, target) if circuit in calendar(y) and measurable(y, circuit)]


def expected_pace(target: int, circuits: list[str], pool) -> dict[str, tuple[pd.Series, float]]:
    """Pace from qualifying and recent form, with settings fitted to earlier seasons only."""
    history = pace_history(range(FIRST, target + 1), pool)
    past, season = history[history["Year"] < target], history[history["Year"] == target]
    model = fit_form(past)
    print(model)
    season = season.assign(Expected=predict(season, model))
    return {c: (season[season["Circuit"] == c].set_index("Driver")["Expected"], model.sd) for c in circuits}


def versions(target: int, circuits: list[str], pool) -> dict[str, list]:
    """The race models to compare, each adding one change to the one before.

    Old: the first version, which learns from the previous year only.
    """
    recent, past = [target - 1], list(range(FIRST, target))
    old = {c: circuit_facts(recent, c) for c in CIRCUITS}
    old_season = season_facts(old)
    jobs = [(target - 1, c, race_model(target - 1, c, old[c], old_season, p, drop=False))
            for p, c in product(PASS_OPTIONS, CIRCUITS)]
    errors = np.reshape(list(pool.map(order_error, jobs)), (len(PASS_OPTIONS), -1)).mean(axis=1)
    single = PASS_OPTIONS[int(errors.argmin())]
    form = expected_pace(target, circuits, pool)
    if circuits[0] not in CIRCUITS:
        facts = {c: circuit_facts(past_years(target, c), c) for c in circuits}
        season = season_facts(facts)
        return {"All past seasons": [race_model(target, c, facts[c], season, single, drop=False) for c in circuits],
                "Recent form": [race_model(target, c, facts[c], season, single, drop=False, form=form[c])
                                for c in circuits],
                "Form and overtaking": [race_model(target, c, facts[c], season, drop=False, form=form[c])
                                        for c in circuits]}
    facts = {c: circuit_facts(past, c) for c in CIRCUITS}
    season = season_facts(facts)
    print(f"Old version: one pass advantage of {single} s, {old_season}\n\nNew version: {season}\n")
    for c, f in facts.items():
        print(c, "wear", {k: round(v, 3) for k, v in f.wear.items()}, "drop from lap", f.drop_onset)
    # Measured inputs, for the README.
    pd.DataFrame([{"Circuit": c, "PassAdvantage": season.pass_advantage[c], "Chances": len(f.chances),
                   "Passes": f.chances["Passed"].sum(),
                   **{f"DropFrom {k.title()}": v for k, v in f.drop_onset.items()}}
                  for c, f in facts.items()]).round(2).to_csv(HERE / "results" / f"measured-{target}.csv", index=False)

    out = {"Old": [race_model(target, c, old[c], old_season, single, drop=False) for c in circuits]}
    if past != recent:
        out["All past seasons"] = [race_model(target, c, facts[c], season, single, drop=False) for c in circuits]
    out["Late drop"] = [race_model(target, c, facts[c], season, single) for c in circuits]
    out["New"] = [race_model(target, c, facts[c], season) for c in circuits]  # and measured overtaking
    # Back to steady wear, with better race pace.
    out["Recent form"] = [race_model(target, c, facts[c], season, single, drop=False, form=form[c]) for c in circuits]
    out["Form and overtaking"] = [race_model(target, c, facts[c], season, drop=False, form=form[c]) for c in circuits]
    return out


def backtest(target: int, group: str) -> None:
    circuits = [c for c in CIRCUITS if c not in NO_DATA.get(target, ())]
    suffix = ""
    if group == "other":
        circuits, suffix = other_circuits(target), "-other"
        print("Circuits:", circuits)
    results = HERE / "results"
    results.mkdir(exist_ok=True)

    with ProcessPoolExecutor() as pool:
        models = versions(target, circuits, pool)
        jobs = [(target, c, m, name == SITE_VERSION) for name, ms in models.items() for c, m in zip(circuits, ms)]
        studies = list(pool.map(study, jobs, chunksize=1))
    studies = {name: studies[i * len(circuits):(i + 1) * len(circuits)] for i, name in enumerate(models)}

    races = [f"{target} {c}" for c in circuits]
    order, ranges = pd.DataFrame(index=races), pd.DataFrame(index=races)
    stops = pd.DataFrame({"Actual": [actual_stops(target, c) for c in circuits],
                          "Previous year": [actual_stops(max(past_years(target, c)) if suffix else target - 1, c)
                                            for c in circuits]}, index=races)
    picks = pd.DataFrame(index=races)
    for name, runs in studies.items():
        tables = [table for table, *_ in runs]
        order[name] = [(t["Predicted"] - t["Actual"]).abs().mean() for t in tables]
        ranges[name] = [t["InRange"].mean() for t in tables]
        stops[name] = [len(pick.stops) for *_, pick in runs]
        picks[name] = [str(pick) for *_, pick in runs]
    order["Grid"] = [(t["Grid"] - t["Actual"]).abs().mean() for t, *_ in studies["Recent form"]]

    order.loc["All races"] = order.mean()
    ranges.loc["All races"] = ranges.mean()
    for name, table in {"order": order, "ranges": ranges, "stops": stops, "picks": picks}.items():
        table.round(3).to_csv(results / f"{name}-{target}{suffix}.csv", index_label="Race")
        print(f"\n{name}\n{table.round(3).to_string()}")
    print("\nRaces with the right number of stops:",
          {c: int((stops[c] == stops["Actual"]).sum()) for c in stops.columns[1:]})

    if target in SITE_YEARS:
        site = [{"race": race, "laps": model.laps,
                 "plans": [{"tyres": p.compounds, "stops": p.stops} for p in plans],
                 "drivers": [{"name": d, "counts": c} for d, c in counts.items()],
                 "result": dict(zip(table["Driver"], table["Actual"].tolist()))}
                for race, model, (table, plans, counts, _) in zip(races, models[SITE_VERSION], studies[SITE_VERSION])]
        saved = json.loads(SITE_DATA.read_text())["races"] if SITE_DATA.exists() else []
        site += [r for r in saved if r["race"] not in races]
        rounds = {f"{y} {c}": (-y, i) for y in SITE_YEARS for i, c in enumerate(calendar(y))}
        site = sorted((r for r in site if r["race"] in rounds), key=lambda r: rounds[r["race"]])
        SITE_DATA.write_text(json.dumps({"runs": RUNS, "races": site}, separators=(",", ":")))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=int, nargs="+", default=[2024, 2025, 2026])
    parser.add_argument("--circuits", nargs="+", default=["main", "other"], choices=["main", "other"])
    args = parser.parse_args()
    for group in args.circuits:
        for target in args.target:
            backtest(target, group)


if __name__ == "__main__":
    main()
