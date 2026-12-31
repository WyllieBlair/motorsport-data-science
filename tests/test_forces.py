"""Forces round a lap, checked where the answer is known."""

import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from racelab.carfit import Circuit
from racelab.forces import forces, tyre_work, without_blinks
from racelab.laptime import G, Car
from racelab.telemetry import Trace

TESTS = Path(__file__).parents[1] / "projects" / "09-what-makes-a-lap-fast" / "car-dynamics" / "engine.test.mjs"
CAR = Car(grip=2.0, downforce=5.0, drag=1.5, power=6e5, mass=800.0, open_drag=0.8)
SPEED, RADIUS, DENSITY = 50.0, 100.0, 1.2


def ring(speed=SPEED, throttle=50.0, brake=0.0, flap=False):
    """A steady lap of a round track."""
    n = 126
    step = np.full(n, 2 * np.pi * RADIUS / n)
    empty = np.empty(0)
    circuit = Circuit("Ring", 2024, 0.0, step, np.full(n, 1 / RADIUS), DENSITY, step.sum() / speed, "XXX",
                      np.arange(n) / n, np.full(n, speed), empty, empty, empty, np.full(n, flap))
    full = np.full(n, 1.0)
    trace = Trace("XXX", step.cumsum() / speed, speed * full, throttle * full, brake * full, flap * full)
    return circuit, trace


def test_steady_cornering_matches_the_textbook():
    f = forces(*ring(), CAR)
    assert f.side == pytest.approx(SPEED**2 / RADIUS / G)
    assert f.ahead == pytest.approx(0, abs=1e-9)
    assert f.drag == pytest.approx(0.5 * DENSITY * 1.5 * SPEED**2 / (800 * G))
    assert f.tyres == pytest.approx(np.hypot(f.side, f.drag))
    assert f.grip == pytest.approx(f.tyres / (1 + 0.5 * DENSITY * 5.0 * SPEED**2 / (800 * G)))
    assert forces(*ring(flap=True), CAR).drag == pytest.approx(0.8 * f.drag)


@pytest.mark.parametrize("throttle, brake, limit", [(100, 0, 0), (0, 1, 1), (50, 0, 2)])
def test_pedals_say_what_limits_the_car(throttle, brake, limit):
    f = forces(*ring(throttle=throttle, brake=brake), CAR)
    assert (f.limit == limit).all()
    assert f.share()[limit] == pytest.approx(1)
    assert f.seconds.sum() == pytest.approx(2 * np.pi * RADIUS / SPEED)


def test_a_faster_lap_works_the_tyres_harder():
    assert tyre_work(forces(*ring(speed=55), CAR)) > tyre_work(forces(*ring(), CAR))


def test_only_short_dips_on_straights_are_ignored():
    limit, seconds = np.array([0, 0, 2, 0, 0, 2, 2, 2, 0, 1, 2, 0]), np.full(12, 0.2)
    straight = np.zeros(12)
    assert without_blinks(limit, seconds, straight).tolist() == [0, 0, 0, 0, 0, 2, 2, 2, 0, 1, 2, 0]
    assert without_blinks(limit, seconds, straight + 3).tolist() == limit.tolist()


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_page_engine():
    run = subprocess.run(["node", "--test", str(TESTS)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
