"""Checks the driver swap, sensor and tyre fit pages against the Python projects and known answers."""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from racelab import sensors

ROOT = Path(__file__).parents[1]
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")


def node(*args, text=None):
    run = subprocess.run(["node", *args], input=text, capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    return run.stdout


def test_page_engines():
    node("--test", str(ROOT / "projects" / "05-driver-vs-car" / "swap.test.mjs"),
         str(ROOT / "projects" / "04-tyres-and-race-pace" / "tyre-wear" / "fit.test.mjs"),
         str(ROOT / "projects" / "37-failing-parts" / "parts.test.mjs"), str(ROOT / "tests" / "drawing.test.mjs"))


def made_up_car(samples=9000, seed=0):
    """Laps of accelerating, holding and braking, with a small error in both sensors."""
    rng, ratio = np.random.default_rng(seed), {2: 0.0105, 3: 0.0135, 4: 0.0165, 5: 0.0195, 6: 0.0225, 7: 0.0255, 8: 0.0285}
    time = np.arange(samples) * 0.25
    lap = (time % 40) / 40
    speed = np.where(lap < 0.7, 90 + 230 * lap / 0.7, 320 - 230 * (lap - 0.7) / 0.3)
    gear = np.clip(np.ceil(speed / 40), 2, 8).astype(int)
    rpm = speed / np.array([ratio[g] for g in gear])
    return pd.DataFrame({"Time": time, "Speed": np.round(speed + rng.normal(0, 0.7, samples)), "Rpm": np.round(rpm * (1 + rng.normal(0, 0.002, samples))),
                         "Gear": gear, "Brake": lap > 0.7})


def test_the_sensor_page_agrees_with_python():
    table = pd.read_csv(ROOT / "projects" / "11-sensor-anomaly-detection" / "results" / "levels.csv").set_index(["Method", "Running"])
    methods = ("Simple limits", "Both together")
    levels = {m: tuple(table.loc[(m, r)].dropna().to_dict() for r in ("Usual", "Unusual")) for m in methods}
    car, start = made_up_car(), 1500.01
    rows = [{"t": t, "speed": s, "rpm": r, "gear": int(g), "brake": bool(b)} for t, s, r, g, b in car.itertuples(index=False)]
    page = json.loads(node(str(ROOT / "projects" / "11-sensor-anomaly-detection" / "compare.mjs"), text=json.dumps({"car": rows, "start": start})))

    assert page["levels"] == {m: list(pair) for m, pair in levels.items()}
    ratios = sensors.gear_ratios(car)
    assert page["ratios"] == pytest.approx({str(g): r for g, r in ratios.items()})
    assert page["usual"] == sensors.usual_speed(car)
    for name, fault in {"stuck": "Stuck", "dropout": "Dropout", "low": "Reads 5% low", "drift": "Slow drift"}.items():
        python = sensors.delays(car, fault, start, levels, np.random.default_rng(0), 120)
        for method in methods:  # within one sample, as Python rounds exact halves the other way
            found = page["found"][name][method]
            assert (np.inf if found is None else found) == pytest.approx(python[method], abs=0.26), (name, method)
