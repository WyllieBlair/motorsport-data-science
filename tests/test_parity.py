"""Checks on simulated championships, where the true worth of each make is known."""

import numpy as np
import pandas as pd
import pytest

from racelab.parity import fit, raw_gap, round_scores

YEARS = list(range(2000, 2012))


def championship(ford: float, seed: int, best_team_is_ford: bool = False) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    team = rng.normal(0, 0.4, 12)
    make = np.array(["Ford", "GM"] * 6)
    if best_team_is_ford:
        team[0] = 1.5
    skill = rng.normal(0, 0.4, 40)
    rows = []
    for year in YEARS:
        seats = rng.permutation(40)[:24]
        switch = rng.random(12) < 0.05
        make = np.where(switch, np.where(make == "Ford", "GM", "Ford"), make)
        if best_team_is_ford:
            make[0] = "Ford"
        level = np.repeat(team + rng.normal(0, 0.2, 12) + ford * (make == "Ford"), 2) + skill[seats]
        for rnd in range(12):
            place = (-(level + rng.normal(0, 0.8, 24))).argsort().argsort() + 1
            rows += [{"Year": year, "Round": rnd, "Race": rnd, "Driver": f"d{seats[i]}", "Team": f"t{i // 2}",
                      "Make": make[i // 2], "Place": place[i]} for i in range(24)]
    return pd.DataFrame(rows)


def test_scores_have_the_same_scale_whatever_the_field():
    small = pd.DataFrame({"Year": 1, "Round": 1, "Race": 1, "Driver": list("abc"), "Team": list("abc"),
                          "Make": "Ford", "Place": [2, 5, 9]})
    scores = round_scores(small).set_index("Driver")["Score"]
    assert scores["a"] > scores["b"] == pytest.approx(0) and scores["a"] == pytest.approx(-scores["c"])


def test_stated_errors_hold_when_the_makes_are_equal():
    off = []
    for seed in range(12):
        gap, error = fit(round_scores(championship(0, seed))).ford_gap(YEARS)
        off.append(gap / error)
    assert np.mean(np.abs(off) < 1.96) >= 0.8


def test_finds_a_real_advantage():
    gap, error = fit(round_scores(championship(0.8, 3))).ford_gap(YEARS)
    assert gap > 1.96 * error


def test_a_great_team_is_not_mistaken_for_a_great_make():
    scores = round_scores(championship(0, 5, best_team_is_ford=True))
    assert abs(fit(scores).ford_gap(YEARS)[0]) < abs(raw_gap(scores, YEARS))
