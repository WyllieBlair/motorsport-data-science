"""Checks on a simulated car, where the one thing the driver changed is known."""

from types import SimpleNamespace

import numpy as np
import pytest

from racelab.breakdown import CAUSES, Trace, abs_use, brake_model, ledger, middle, offset

CORNER = SimpleNamespace(Corner=1, Start=0, End=800)
APEX = 400
MODEL = (-1.5, -20.0, 0.0)  # m/s^2: rolling to a stop, and what a full push of the pedal adds


def drive(brake_at=280, pedal=0.6, off_at=380, power_at=400, entry=70.0, wide=0.0, power=5.0):
    """Flat out, brake, coast, then accelerate, one metre at a time."""
    s = np.arange(0, 801.0)
    brake = np.where((s > brake_at) & (s <= off_at), pedal, 0.0)
    throttle = np.where((s <= brake_at) | (s > power_at), 1.0, 0.0)
    rate = np.where(brake > 0, MODEL[0] + MODEL[1] * brake, np.where(throttle > 0, power, MODEL[0]))
    rate[s <= brake_at] = 0  # already at top speed
    speed = np.sqrt(entry**2 + 2 * np.r_[0, np.cumsum(rate[1:])])
    x = s.copy()
    y = wide * np.exp(-(((s - APEX) / 60) ** 2))
    driven = np.hypot(np.gradient(x), np.gradient(y))
    slowness = (driven[1:] + driven[:-1]) / (speed[1:] + speed[:-1])
    return Trace(s, np.r_[0, np.cumsum(slowness)], speed, brake, throttle,
                 0.02 * speed * (np.abs(s - APEX) < 60), np.zeros(len(s)), x, y)


BEST = drive()


def test_the_model_learns_the_brakes():
    laps = [drive(pedal=p) for p in (0.4, 0.5, 0.6, 0.7)]
    assert brake_model(laps)[1] == pytest.approx(MODEL[1], rel=0.02)


@pytest.mark.parametrize("change, cause", [
    ({"brake_at": 270}, "BrakingPoint"), ({"pedal": 0.68}, "Pressure"), ({"off_at": 386}, "Release"),
    ({"power_at": 440}, "Rolling"), ({"entry": 66.0}, "CarriedIn"), ({"power": 4.0}, "Throttle"),
    ({"wide": 12.0}, "Distance"),
])
def test_the_one_thing_that_changed_gets_the_blame(change, cause):
    result = ledger(drive(**change), BEST, CORNER, MODEL)
    assert sum(result[name] for name in CAUSES) == pytest.approx(result["Lost"], abs=1e-9)
    assert result["Lost"] > 0.01
    assert max(CAUSES, key=lambda name: result[name]) == cause
    assert result[cause] == pytest.approx(result["Lost"], rel=0.1)


def test_several_changes_at_once_still_add_up():
    result = ledger(drive(brake_at=290, pedal=0.7, off_at=384, power_at=415), BEST, CORNER, MODEL)
    assert sum(result[name] for name in CAUSES) == pytest.approx(result["Lost"], abs=1e-9)
    assert result["BrakingPoint"] < 0 < result["Pressure"]  # later braking gained, harder braking cost


def test_apex_speed_shares_add_up():
    slower = drive(pedal=0.66)
    result = ledger(slower, BEST, CORNER, MODEL)
    at = int(BEST.v.argmin())
    gap = 3.6 * (slower.v[at] - BEST.v[at])
    assert sum(result[f"Apex{name}"] for name in CAUSES if name != "Distance") == pytest.approx(gap, abs=1e-6)


def test_line_and_grip():
    tight = drive()
    tight.yaw_rate = 1.1 * tight.yaw_rate
    a, b = middle(tight, BEST, CORNER), middle(BEST, BEST, CORNER)
    assert b["Radius"] / a["Radius"] == pytest.approx(1.1)
    assert a["Grip"] / b["Grip"] == pytest.approx(1.1)
    assert offset(drive(wide=3.0), BEST)[APEX] == pytest.approx(3.0, abs=0.01)


def test_abs_is_split_between_straights_and_turning():
    lap = drive()
    lap.abs_on = np.where((lap.s >= 300) & (lap.s < 380), 1.0, 0.0)  # turning starts at 341
    used = abs_use(lap)
    assert used["Straight"] == pytest.approx(np.gradient(lap.t)[300:341].sum())
    assert used["Turning"] == pytest.approx(np.gradient(lap.t)[341:380].sum())
