"""Freeze everything the 2027 forecasts use, before the season starts. Run once.

Writes frozen/stop-model.json, frozen/prerace.json and frozen/manifest.json. The manifest has the
fingerprint of every file a forecast depends on, and forecast.py refuses to run if one has changed.

Usage: python freeze.py
"""

import json
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from racelab import frozen, timing
from racelab.form import fit_form

HERE = Path(__file__).parent
sys.path += [str(HERE.parent / "simulator"), str(HERE.parent / "live-race")]

import chances  # noqa: E402
import run as simulator  # noqa: E402
from pace_history import calendar, pace_history  # noqa: E402
from prerace import circuit_facts, race_model, season_facts  # noqa: E402

FROZEN = HERE / "frozen"
SEASONS = range(2023, 2027)
CODE = [
    "docs/control-room/engine.js", "docs/control-room/model.json", "docs/pit-wall/engine.js", "docs/pit-wall/model.json",
    "projects/23-control-room/live-race/races.mjs", "projects/23-control-room/live-race/chances.py",
    "projects/23-control-room/forecasts/during.mjs", "projects/23-control-room/forecasts/forecast.py",
    "projects/23-control-room/forecasts/score.py",
    "projects/23-control-room/forecasts/frozen/stop-model.json", "projects/23-control-room/forecasts/frozen/prerace.json",
    "projects/23-control-room/forecasts/frozen/answer.json",
    "projects/23-control-room/simulator/pace_history.py", "projects/23-control-room/simulator/prerace.py",
    "src/racelab/form.py", "src/racelab/frozen.py", "src/racelab/openf1.py", "src/racelab/pace.py",
    "src/racelab/stops.py", "src/racelab/strategy.py", "src/racelab/timing.py", "src/racelab/tyres.py",
]


def one_pass_advantage(pool) -> float:
    """The simulator's single overtaking value, chosen on 2026 with facts from 2025, as in its backtest."""
    circuits = [c for c in simulator.CIRCUITS if c not in simulator.NO_DATA[2026]]
    facts = {c: circuit_facts([2025], c) for c in circuits}
    season = season_facts(facts)
    jobs = [(2026, c, race_model(2026, c, facts[c], season, p, drop=False)) for p in simulator.PASS_OPTIONS for c in circuits]
    errors = np.reshape(list(pool.map(simulator.order_error, jobs)), (len(simulator.PASS_OPTIONS), -1)).mean(axis=1)
    return simulator.PASS_OPTIONS[int(errors.argmin())]


def prerace(pool) -> dict:
    """What the simulator knows about each circuit and season, from 2023 to 2026."""
    known = sorted({c for year in SEASONS for c in calendar(year)})
    known = {c: years for c in known if (years := simulator.past_years(2027, c))}
    facts = {c: circuit_facts(years, c) for c, years in known.items()}
    season = season_facts(facts)
    kept = ("laps", "offset", "wear", "max_stint", "pit_loss", "pit_sd", "lap_sd")
    return {
        "form": asdict(fit_form(pace_history(SEASONS, pool))), "pass_advantage": one_pass_advantage(pool),
        "season": {name: getattr(season, name) for name in ("pace_slope", "pace_sd", "safety_car_rate", "retirement_rate")},
        "circuits": {c: {"years": f.years, **{name: getattr(f, name) for name in kept}} for c, f in facts.items()},
    }


def main() -> None:
    if (FROZEN / "manifest.json").exists():
        raise SystemExit("Already frozen. A second freeze would make the test unfair.")
    warnings.filterwarnings("ignore", message=".*Maximum iterations.*")
    FROZEN.mkdir(exist_ok=True)
    db = timing.connect()
    past = pd.concat([chances.rows(db, year) for year in SEASONS], ignore_index=True)
    model, usual = chances.fit(past)
    stop_model = {"races": int(past["Key"].nunique()), "usual": usual.to_dict(), **frozen.plain(model)}
    (FROZEN / "stop-model.json").write_text(json.dumps(stop_model, separators=(",", ":")), encoding="utf-8")
    with ProcessPoolExecutor() as pool:
        (FROZEN / "prerace.json").write_text(json.dumps(prerace(pool), indent=1), encoding="utf-8")
    manifest = {"frozen": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"), "files": frozen.fingerprints(CODE)}
    (FROZEN / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
