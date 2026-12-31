"""Runs the control room's JavaScript checks with the rest of the tests."""

import shutil
import subprocess
from pathlib import Path

import pytest

TESTS = Path(__file__).parents[1] / "projects" / "23-control-room" / "live-race" / "engine.test.mjs"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_control_room_engine():
    run = subprocess.run(["node", "--test", str(TESTS)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
