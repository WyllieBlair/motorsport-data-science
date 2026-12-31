"""Runs the one-stop or two-stop page's JavaScript checks, and compares it with the simulator."""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from racelab.strategy import RaceModel, Strategy, clean_air_time

ROOT = Path(__file__).parents[1]
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")


@needs_node
def test_engine():
    tests = ROOT / "projects" / "23-control-room" / "simulator" / "stops.test.mjs"
    run = subprocess.run(["node", "--test", str(tests)], capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stdout + run.stderr


@needs_node
def test_plans_cost_the_same_as_in_the_simulator():
    circuits = json.loads((ROOT / "docs" / "stops" / "model.json").read_text())["circuits"]
    code = f"""
import {{ bestPlan }} from {json.dumps((ROOT / "docs" / "stops" / "engine.js").as_uri())};
const start = {{ lap: 0, tyre: null, age: 0, free: false }};
const circuits = {json.dumps(circuits)};
console.log(JSON.stringify(Object.values(circuits).map(c => bestPlan(c, start, 2))));
"""
    out = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, check=True).stdout
    for circuit, plan in zip(circuits.values(), json.loads(out), strict=True):
        model = RaceModel.__new__(RaceModel)
        facts = {"laps": circuit["laps"], "pit_loss": circuit["pitLoss"], "offset": circuit["offset"],
                 "wear": circuit["wear"], "drop_onset": {}, "drop_rate": 0.0}
        for key, value in facts.items():
            object.__setattr__(model, key, value)
        assert np.isclose(clean_air_time(model, Strategy(tuple(plan["tyres"]), tuple(plan["stops"]))), plan["loss"])
