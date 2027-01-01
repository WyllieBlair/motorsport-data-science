"""The sideslip filter, checked on a made-up car whose tyres and sideslip are known exactly."""

import numpy as np
import pandas as pd
import pytest

from racelab import sideslip
from racelab.laptime import G

RATE, RADIUS, SPEED, SECONDS = 60, 6_371_000, 35.0, 60
CAR = sideslip.Car(ratio=15, centre=0, inertia=1.5, height=0.18, downforce=0, stiff_front=18, stiff_rear=22, shape_front=1.3,
                   shape_rear=1.3, grip_front=1.6, grip_rear=1.7)


def drive(path, grip: float = 1.0, hard: float = 15.0, slope: float = 0.0):
    """A lap of left and right bends, as a lap file, driven by someone who steers for the yaw rate they want."""
    n, fine = SECONDS * RATE, 10
    step = 1 / RATE / fine
    sideways = yaw_rate = yaw = east = north = held = 0.0
    rows = []
    for k in range(n):
        want = hard * grip * np.sin(2 * np.pi * k / RATE / 12) / SPEED
        for _ in range(fine):
            held += step * 3 * (want - yaw_rate)
            wheel = CAR.ratio * (want * sideslip.WHEELBASE / SPEED + 0.4 * (want - yaw_rate) + held)
            front, rear = sideslip.axles(CAR, sideways, yaw_rate, SPEED, wheel, 0.0, G, grip)
            sideways += step * (front + rear + slope - yaw_rate * SPEED)
            yaw_rate += step * ((1 - sideslip.FRONT_SHARE) * front - sideslip.FRONT_SHARE * rear) * sideslip.WHEELBASE / CAR.inertia
            yaw += step * yaw_rate
            east += step * (SPEED * np.cos(yaw) - sideways * np.sin(yaw))
            north += step * (SPEED * np.sin(yaw) + sideways * np.cos(yaw))
        rows.append((SPEED, wheel, front + rear, yaw_rate, yaw - np.pi / 2, np.degrees(north / RADIUS),
                     np.degrees(east / RADIUS), np.arctan(sideways / SPEED)))
    table = pd.DataFrame(rows, columns=["Speed", "SteeringWheelAngle", "LatAccel", "YawRate", "Yaw", "Lat", "Lon", "Known"])
    table.assign(LapDistPct=np.linspace(0, 1, n), Brake=0.0, Throttle=0.5, LongAccel=0.0, VertAccel=G,
                 PositionType=3).to_csv(path, index=False)
    return sideslip.read(path, SECONDS), table["Known"].to_numpy()


@pytest.fixture(scope="module")
def dry(tmp_path_factory):
    return drive(tmp_path_factory.mktemp("laps") / "dry.csv")


def error(lap, result) -> float:
    return sideslip.score([lap], [result["Sideslip"].to_numpy()])["RMS"]


def test_the_reference_finds_the_true_angle_and_its_sign(dry):
    lap, known = dry
    assert np.degrees(np.abs(known).max()) > 1.8
    assert np.degrees(np.abs(lap["True"] - known)[60:-60]).max() < 0.1


def test_the_filter_finds_sideslip_it_is_never_shown(dry):
    lap, _ = dry
    result, = sideslip.run([lap.assign(**{"True": np.nan})], CAR)
    assert error(lap, result) < 0.15 < 1.3 < sideslip.score([lap], [np.zeros(len(lap))])["RMS"]
    inside = np.abs(result["Sideslip"] - lap["True"]) < sideslip.SIGMA95 * result["Spread"]
    assert inside[sideslip.counted(lap)].mean() > 0.95


def test_the_filter_uses_only_the_past(dry):
    lap, _ = dry
    changed = lap.copy()
    changed.loc[2000:, ["Wheel", "YawRate", "Side", "Speed", "Ahead", "Up"]] *= 1.2
    before, after = (sideslip.run([x], CAR)[0]["Sideslip"] for x in (lap, changed))
    assert np.array_equal(before[:2000], after[:2000]) and not np.allclose(before[2000:], after[2000:])


def test_laps_run_together_match_laps_run_alone(dry):
    lap, _ = dry
    short = lap.iloc[:1500]
    together = sideslip.run([short, lap], CAR)
    for one, both in zip((short, lap), together):
        assert np.allclose(sideslip.run([one], CAR)[0], both)


def test_it_notices_a_slippery_track(tmp_path):
    lap, _ = drive(tmp_path / "wet.csv", grip=0.7)
    result, = sideslip.run([lap], CAR)
    assert result["Grip"].iloc[1200:].median() == pytest.approx(0.7, abs=0.1)
    fixed, = sideslip.run([lap], CAR, sideslip.replace(sideslip.Tuning(), grip=1e-6))
    later = lap["Time"] > 30  # it starts out expecting a dry track
    assert error(lap[later], result[later]) < 0.7 * error(lap[later], fixed[later])


def test_it_survives_a_banked_road(tmp_path):
    lap, _ = drive(tmp_path / "banked.csv", slope=0.5)
    assert error(lap, sideslip.run([lap], CAR)[0]) < 0.35
    assert sideslip.score([lap], [sideslip.adding_up(lap, 4)])["RMS"] > 0.7


def test_fitting_finds_tyres_that_push_like_the_real_ones(dry):
    lap, _ = dry
    found = sideslip.fit([lap])
    use = lap.iloc[60:-60]
    given = [use["Speed"] * np.tan(use["True"]), *(use[c] for c in ("YawRate", "Speed", "Wheel", "Ahead", "Up"))]
    for a, b in zip(sideslip.axles(found, *given), sideslip.axles(CAR, *given)):
        assert np.abs(a - b).max() < 0.35


def test_linear_tyres_agree_when_slip_is_small_and_never_let_go():
    plain = sideslip.linear(CAR)
    small, large = ([sideslip.axles(car, v, 0.0, 30.0, 0.0, 0.0, G)[1] for car in (CAR, plain)] for v in (0.05, 6.0))
    assert small[0] == pytest.approx(small[1], rel=0.01)
    assert abs(large[1]) > 2 * abs(large[0])


def test_only_corners_on_the_circuit_count(dry):
    lap, _ = dry
    off = lap.assign(OnTrack=lap.index < 1000)
    assert sideslip.counted(lap).sum() > sideslip.counted(off).sum() > 0
    assert not sideslip.counted(off)[1000:].any()
