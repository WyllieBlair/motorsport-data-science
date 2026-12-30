"""Runs the operations centre's JavaScript checks, and checks the write-up against the saved results."""

import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

PROJECT = Path(__file__).parents[1] / "projects" / "26-operations-centre"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_operations_centre_engine():
    run = subprocess.run(["node", "--test", str(PROJECT / "engine.test.mjs")], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr


def test_write_up_matches_the_saved_shifts():
    text = (PROJECT / "README.md").read_text(encoding="utf-8")
    shifts = pd.read_csv(PROJECT / "results" / "shifts.csv")
    assert shifts["shift"].nunique() == 500
    names = {"arrival": "Oldest first", "severity": "Most serious rule first", "model": "Ranking model"}
    for (load, order), rows in shifts[shifts["order"].isin(names)].groupby(["load", "order"]):
        lost, minutes = (rows["reached"] >= 4).sum(), rows["minutes from entry to finding it"].median()
        row = f"| {names[order]} | {minutes:.0f} min | {lost} of 500 |"
        usual, _, busy = text.partition("| Usual day ")[2].partition("| Busy day ")
        assert row in (usual if load == "usual" else busy), row
