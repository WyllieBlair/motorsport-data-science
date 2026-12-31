"""Write forecasts for a race with everything frozen before the 2027 season.

`before` forecasts the finishing order after qualifying. It refuses once the race has started, so
the commit that adds the file shows it was made in time. `during` replays a finished race and
forecasts it at a quarter, half and three quarters of the way, using only the laps up to there.
OpenF1 closes its free access while cars are on track, so those can't be made live.

Usage: python forecast.py before 2027 Melbourne
       python forecast.py during 2027 Melbourne
       python forecast.py before 2026 "Yas Marina Circuit" --rehearse   # a past race, printed and not saved
"""

import argparse
import json
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from racelab import frozen, openf1, timing
from racelab.form import FormModel, predict
from racelab.stops import add_age_share
from racelab.strategy import RaceModel, candidates, clean_air_time, simulate

HERE = Path(__file__).parent
FROZEN = HERE / "frozen"
sys.path += [str(HERE.parent / "simulator"), str(HERE.parent / "live-race")]

import chances  # noqa: E402
from pace_history import calendar, race_rows  # noqa: E402

RUNS = 2000
KEPT = 400  # simulated races saved with the forecast, so that it can be scored among the cars that finish
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"  # one for each place on the grid
RIVAL_MARGIN = 10  # cars use any plan within this many seconds of the quickest, as in the simulator


def read(name: str) -> dict:
    return json.loads((FROZEN / name).read_text(encoding="utf-8"))


def require_frozen() -> dict:
    manifest = read("manifest.json")
    if different := frozen.changed(manifest["files"]):
        raise SystemExit("These files have changed since the freeze, so a forecast would not be fair:\n  "
                         + "\n  ".join(different) + "\nRun it from the commit that added frozen/manifest.json.")
    return manifest


def earlier(job: tuple[int, int, str]) -> pd.DataFrame | None:
    """One earlier race of the season, or nothing if the source has no timing for it."""
    try:
        return race_rows(job)
    except openf1.HTTPError as error:
        if error.code != 404:
            raise
        print("No timing for", job[2])
        return None


def before(year: int, circuit: str, fresh: bool = True) -> dict:
    """The finishing order the simulator expects, from qualifying and earlier races that season."""
    saved = read("prerace.json")
    if circuit not in saved["circuits"]:
        raise SystemExit(f"No earlier race at {circuit} to learn from, so there is no forecast.")
    facts = saved["circuits"][circuit]
    rounds = calendar(year)
    jobs = [(year, i, c) for i, c in enumerate(rounds, 1) if i < rounds.index(circuit) + 1]
    key = openf1.session_key(year, circuit, "Qualifying")
    for endpoint in ("starting_grid", "session_result"):  # penalties can change these until the race
        if fresh:
            openf1.cache_path(endpoint, session_key=key).unlink(missing_ok=True)
    grid = openf1.qualifying(year, circuit)
    now = grid[["Driver", "QualiGap"]].rename(columns={"QualiGap": "QualiPace"}).assign(
        RacePace=np.nan, Year=year, Round=len(jobs) + 1, Circuit=circuit)
    with ProcessPoolExecutor() as pool:
        season = pd.concat([*(t for t in pool.map(earlier, jobs) if t is not None), now], ignore_index=True)
    model = FormModel(**saved["form"])
    expected = predict(season, model)[season["Round"] == len(jobs) + 1].to_numpy()
    result = openf1.get("session_result", session_key=key)
    pole = min(t for times in result["duration"] if isinstance(times, list) for t in times if t)
    race = RaceModel(
        drivers=tuple(grid["Driver"]), pace=pole * (expected - expected.min()), pace_sd=pole * model.sd,
        pass_advantage=saved["pass_advantage"], safety_car_rate=saved["season"]["safety_car_rate"],
        retirement_rate=saved["season"]["retirement_rate"], **{k: v for k, v in facts.items() if k != "years"})
    plans = candidates(race)
    best = clean_air_time(race, plans[0])
    rivals = [p for p in plans if clean_air_time(race, p) <= best + RIVAL_MARGIN]
    places = simulate(race, rivals, RUNS)
    # The place a car can expect if it finishes. A retirement would drag every range to the back.
    finishing = simulate(replace(race, retirement_rate=0.0), rivals, RUNS)
    low, high = np.percentile(finishing, [10, 90], axis=0)
    cars = [{"driver": d, "grid": i + 1, "mean": round(float(finishing[:, i].mean()), 2), "low": int(low[i]), "high": int(high[i]),
             **{name: round(float((places[:, i] <= n).mean()), 3) for name, n in (("win", 1), ("podium", 3), ("points", 10))}}
            for i, d in enumerate(race.drivers)]
    return {"race": f"{year} {circuit}", "cars": sorted(cars, key=lambda c: c["mean"]),
            "orders": ["".join(LETTERS[i] for i in run.argsort()) for run in finishing[:KEPT]]}


def during(year: int, circuit: str, folder: Path) -> None:
    """Both versions of the control room at three points of a finished race."""
    db = timing.connect()
    timing.update(db, (year,))
    timing.export(db)
    key = next((k for k, c in timing.ready(db, year) if c == circuit), None)
    if key is None:
        raise SystemExit(f"{year} {circuit} is not in the store, or a check has put it on hold.")
    model = read("stop-model.json")
    rows = add_age_share(chances.race_rows_of(db, key, forecast=True), pd.Series(model["usual"]))
    found = chances.by_lap(rows.assign(Chance=frozen.chance(model, rows).round(4)))
    timing.EXPORT.joinpath("chances-now.json").write_text(json.dumps({key: found}), encoding="utf-8")
    subprocess.run(["node", str(HERE / "during.mjs"), str(key), str(folder)], check=True)


def slug(circuit: str) -> str:
    return circuit.lower().replace(" ", "-")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("when", choices=["before", "during"])
    parser.add_argument("year", type=int)
    parser.add_argument("circuit")
    parser.add_argument("--rehearse", action="store_true", help="try it on a past race without saving a forecast")
    options = parser.parse_args()
    manifest = require_frozen()
    folder = timing.EXPORT if options.rehearse else HERE / "made" / str(options.year)
    folder.mkdir(parents=True, exist_ok=True)
    if options.when == "during":
        during(options.year, options.circuit, folder)
        return
    if not options.rehearse:  # dates can move
        for kind in ("Race", "Qualifying"):
            openf1.cache_path("sessions", year=options.year, session_name=kind).unlink(missing_ok=True)
    sessions = openf1.get("sessions", year=options.year, session_name="Race")
    start = pd.Timestamp(sessions.loc[sessions["circuit_short_name"] == options.circuit, "date_start"].iloc[0])
    now = pd.Timestamp.now(tz="UTC")
    if now >= start and not options.rehearse:
        raise SystemExit(f"The race started at {start}. It is too late for a forecast.")
    path = folder / f"{slug(options.circuit)}-before.json"
    if path.exists() and not options.rehearse:
        raise SystemExit("This race already has a forecast, and it can't be replaced.")
    forecast = {"made": now.isoformat(timespec="seconds"), "starts": start.isoformat(), "frozen": manifest["frozen"],
                **before(options.year, options.circuit, fresh=not options.rehearse)}
    path.write_text(json.dumps(forecast, indent=1) + "\n", encoding="utf-8")
    print(pd.DataFrame(forecast["cars"]).to_string(index=False), "\n", path)


if __name__ == "__main__":
    main()
