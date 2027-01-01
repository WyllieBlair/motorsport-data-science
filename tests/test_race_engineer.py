"""Runs the race engineer's JavaScript checks with the rest of the tests, and checks the circuit and the numbers in its write-up."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
PROJECT = ROOT / "projects" / "38-race-engineer"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
@pytest.mark.parametrize("name", ["engine", "air", "traces", "rain", "world", "look", "learning"])
def test_engine(name):
    run = subprocess.run(["node", "--test", str(PROJECT / f"{name}.test.mjs")], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr


def test_the_circuit_has_its_real_hills():
    circuit = json.loads((ROOT / "docs/race-engineer/circuit.json").read_text())
    land = json.loads((PROJECT / "results/land.json").read_text())
    assert 42 < max(circuit["height"]) - min(circuit["height"]) < 44
    assert land["height_correlation"] > 0.99 and land["height_spread_m"] < 1  # a satellite says the same
    assert land["middle_error_m"] < 1.5  # and OpenStreetMap draws the track in the same place


def test_the_write_up_gives_the_measured_numbers():
    checks = json.loads((PROJECT / "results/checks.json").read_text())
    text = (PROJECT / "README.md").read_text(encoding="utf-8")
    assert checks["check"]["laps"] == 14 and checks["check"]["time"] < 1 and round(checks["check"]["speed"]) == 8
    assert f"{checks['check']['flat']} km/h on those 14 laps, against {checks['check']['speed']}" in text
    assert f"{checks['fuel']['measured']:.3f} seconds a lap" in text and f"The model says {checks['fuel']['model']:.3f}" in text


def test_the_write_up_gives_the_drivers_own_numbers():
    driver = json.loads((PROJECT / "results/driver.json").read_text())
    page = json.loads((ROOT / "docs/race-engineer/learner.json").read_text())
    text = (PROJECT / "README.md").read_text(encoding="utf-8")
    for row, key in (("Flying lap after", "last_lap"), ("That first flying lap", "first_lap")):
        cells = next(line for line in text.splitlines() if line.startswith(f"| {row}")).split("|")[2:4]
        assert [c.strip() for c in cells] == [f"{int(driver[s][key] // 60)}:{driver[s][key] % 60:05.2f}" for s in "12"]
    assert page["stages"][-1]["seconds"] == driver["1"]["last_lap"] and page["steady"] == [driver[s]["still_going_of_100"] for s in "12"]
