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


def test_no_air_goes_through_the_wing_or_the_ground():
    flow = aero.panel(0.15, 4, 0.04, 0.12)
    assert flow["leak"] < 1e-9
    assert flow["y"].min() == pytest.approx(0.15, abs=1e-3)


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
    for ours, theirs in (("model_cl", "cl"), ("model_cd", "cd"), ("ideal", "ideal"), ("cl_down", "true_cl"), ("cd", "true_cd")):
        assert [w[theirs] for w in page["wings"]] == pytest.approx(python[ours].tolist(), abs=2e-4), ours
    assert np.mean([abs(c["clf"] - c["true"][1]) for c in page["cars"]]) < 0.004
