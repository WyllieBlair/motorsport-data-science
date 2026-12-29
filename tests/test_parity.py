"""Checks on simulated championships, where the true worth of each make is known."""

import numpy as np
import pandas as pd
import pytest

from racelab.parity import best_cars, fit, raw_gap, round_scores, within_season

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


def test_a_change_during_a_season_is_found():
    rng = np.random.default_rng(1)
    rows = [{"Year": 1, "Round": r, "Driver": f"d{t}{s}", "Team": f"t{t}", "Make": "Ford" if t % 2 else "GM",
             "Score": t / 10 + (0.6 if t % 2 and r >= 6 else 0) + rng.normal(0, 0.2)}
            for t in range(12) for s in range(2) for r in range(1, 13)]
    found = within_season(pd.DataFrame(rows), 1, 6)
    assert found["Change"] == pytest.approx(0.6, abs=0.2) and found["Change"] > found["Margin95"]
    assert (found["FordTeams"], found["GMTeams"]) == (6, 6)


def test_losing_weak_teams_moves_the_average_but_not_the_model():
    raw_moves, model_moves = [], []
    for seed in range(6):
        races = championship(0, seed)
        level = races.groupby("Team")["Place"].mean().sort_values()
        fords = [t for t in level.index if (races.loc[races["Team"] == t, "Make"] == "Ford").all()]
        gone = races["Team"].isin(fords[len(fords) // 2:]) & (races["Year"] >= 2004)
        everyone, rest = round_scores(races), round_scores(races[~gone])
        raw_moves.append(raw_gap(rest, YEARS) - raw_gap(everyone, YEARS))
        model_moves.append(fit(rest).ford_gap(YEARS)[0] - fit(everyone).ford_gap(YEARS)[0])
    assert np.mean(raw_moves) > 0.03
    assert abs(np.mean(model_moves)) < 0.03


def test_best_cars_compares_the_same_number_of_each():
    rows = [{"Year": 1, "Round": r, "Make": m, "Driver": f"{m}{i}", "Score": s}
            for r in range(5) for m, levels in (("Ford", [1.0, 0.0]), ("GM", [0.8, 0.6, -2.0, -2.0]))
            for i, s in enumerate(levels)]
    assert best_cars(pd.DataFrame(rows), 2)[1] == pytest.approx(-0.2)
