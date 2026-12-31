"""Runs the racing line map's JavaScript checks with the rest of the tests."""

import shutil
import subprocess
from pathlib import Path

import pytest

TESTS = Path(__file__).parents[1] / "projects" / "09-what-makes-a-lap-fast" / "racing-line" / "engine.test.mjs"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_map_engine():
    run = subprocess.run(["node", "--test", str(TESTS)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
