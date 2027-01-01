"""Checks the ideal flow against known answers, the learned part on made-up data, and the page against Python."""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from racelab import aero

PROJECT = Path(__file__).parents[1] / "projects" / "34-aero-setup-model"


def test_far_from_the_ground_it_matches_the_textbook_answer_for_a_thin_wing():
    # The textbook answer is 2 pi sin(angle), plus 0.77 of the thickness.
    lift = [aero.panel(200, angle, 0, 0.04)["cl"] for angle in (2, 4)]
    assert lift == pytest.approx([2 * np.pi * np.sin(np.radians(a)) * (1 + 0.77 * 0.04) for a in (2, 4)], rel=0.01)
    assert aero.panel(200, 0, 0, 0.12)["cl"] == pytest.approx(0, abs=1e-3)


def test_the_wing_sits_at_the_height_asked_for():
    assert aero.panel(0.15, 4, 0.04, 0.12)["y"].min() == pytest.approx(0.15, abs=1e-3)


def test_the_slow_layer_grows_on_a_flat_plate_as_the_textbook_says():
    # A turbulent layer on a flat plate: momentum thickness 0.036 x / Re_x^0.2, within about a tenth.
    s = np.linspace(0.005, 1, 120)
    thick, shape, away = aero.slow_layer(s, np.ones(120))
    assert thick[-1] == pytest.approx(0.036 * aero.REYNOLDS**-0.2, rel=0.12)
    assert 1.2 < shape[-1] < 1.6 and away == 1


def test_friction_takes_downforce_away_and_most_near_the_ground():
    kept = [aero.friction(h, 4, 0.04, 0.12)["cl"] / aero.panel(h, 4, 0.04, 0.12)["cl"] for h in (0.12, 0.3, 2)]
    assert kept == sorted(kept) and kept[-1] < 1


def test_a_hair_of_difference_in_the_wing_makes_a_hair_in_the_answer():
    # The air and the slow layer used to chase each other for ever, which shook the answer by up to 2%.
    a, b = (aero.friction(h, 1.17, 0.059, 0.1126) for h in (0.2, 0.2000001))
    assert all(abs(a[k] / b[k] - 1) < 5e-4 for k in ("cl", "cd", "layer"))


def test_left_out_errors_match_really_leaving_points_out():
    rng = np.random.default_rng(1)
    x = rng.uniform(-1, 1, (25, 2))
    y = np.sin(2 * x[:, 0]) + x[:, 1]
    model = aero.GP().fit(x, y)
    guess, sd = model.with_rows(x[1:], y[1:]).predict(x[:1])
    assert model.left_out()[0] == pytest.approx((y[0] - guess[0]) / sd[0], rel=0.05)


def test_theory_promises_more_downforce_closer_to_the_ground():
    lift = [aero.panel(h, 4, 0.04, 0.12)["cl"] for h in (0.1, 0.2, 0.4, 5)]
    assert lift == sorted(lift, reverse=True)


def test_the_answer_does_not_depend_on_how_finely_the_wing_is_cut():
    assert aero.panel(0.15, 4, 0.04, 0.12, 60)["cl"] == pytest.approx(aero.panel(0.15, 4, 0.04, 0.12, 120)["cl"], rel=0.01)


def test_the_learned_part_recovers_a_curve_and_is_less_sure_far_away():
    rng = np.random.default_rng(0)
    x = rng.uniform(-1, 1, (60, 2))
    y = np.sin(3 * x[:, 0]) + x[:, 1]
    model = aero.GP().fit(x, y)
    new = rng.uniform(-0.9, 0.9, (40, 2))
    guess, near = model.predict(new)
    assert np.abs(guess - np.sin(3 * new[:, 0]) - new[:, 1]).max() < 0.05
    assert model.predict([[4.0, 4.0]])[1][0] > 10 * near.max()


def test_breaking_point_splits_two_groups():
    assert 2 < aero.breaking_point([1, 1.5, 2, 3, 4], [True, True, True, False, False]) < 3


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_the_page_gives_the_same_answers_as_python():
    run = subprocess.run(["node", str(PROJECT / "engine.mjs")], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    page = json.loads(run.stdout)
    python = pd.read_csv(PROJECT / "results" / "unseen-wings.csv")
    for ours, theirs in (("model_cl", "cl"), ("model_cd", "cd"), ("model_cl_sd", "sd"), ("theory_ideal", "ideal"), ("theory_cl", "theory_cl"), ("theory_cd", "theory_cd"), ("cl_down", "true_cl"), ("cd", "true_cd")):
        apart = np.abs(np.array([w[theirs] for w in page["wings"]]) / python[ours].to_numpy() - 1)
        # Where the slow layer has come away, rounding in the last digit already moves the answer by up to 0.1%.
        assert apart.max() < 2e-3 and np.median(apart) < 1e-4, ours
    assert np.mean([abs(c["clf"] - c["true"][1]) for c in page["cars"]]) < 0.004
