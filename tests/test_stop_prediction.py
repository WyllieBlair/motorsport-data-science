"""Checks on a simulated race where every stop is known."""

import numpy as np
import pandas as pd
import pytest

from racelab.stops import (AHEAD, INPUTS, AgeRule, add_age_share, caught, log_loss, methods, race_rows, track_periods,
                           usual_stints)

STOPS = {"AAA": 10, "BBB": 12, "CCC": 20, "DDD": 15}
START = {"AAA": 0.0, "BBB": 2.0, "CCC": 5.0, "DDD": 30.0}
TEAMS = {"AAA": "Red", "BBB": "Blue", "CCC": "Red", "DDD": "Blue"}


def race(stops=STOPS, laps=30, early=0):
    """`early` is how many laps before the pit visit the source starts the new stint."""
    rows = []
    for driver, stop in stops.items():
        clock = START[driver]
        for lap in range(1, laps + 1):
            time = 90.0 + 20.0 * (lap == stop + 1)
            clock += time
            new = lap > stop - early
            rows.append({
                "Driver": driver, "LapNumber": lap, "Stint": 1 + new,
                "Compound": "HARD" if new else "MEDIUM", "TyreLife": lap - (stop - early) * new,
                "LapTime": time, "Time": clock, "PitIn": lap == stop, "NewTyres": lap == stop, "PitOut": lap == stop + 1, "Green": True,
            })
    return pd.DataFrame(rows)


def row(table, driver, lap):
    return table[(table["Driver"] == driver) & (table["Lap"] == lap)].iloc[0]


def test_target_is_a_stop_within_the_next_laps():
    table = race_rows(race(), [], TEAMS)
    laps = table.loc[(table["Driver"] == "AAA") & table["Stop"], "Lap"].tolist()
    assert laps == list(range(10 - AHEAD, 10))
    assert table.loc[(table["Driver"] == "AAA") & table["NextLap"], "Lap"].tolist() == [9]


def test_inputs_describe_the_moment():
    table = race_rows(race(), [], TEAMS)
    bbb = row(table, "BBB", 9)
    assert (bbb["Position"], bbb["GapAhead"], bbb["GapBehind"]) == (2, pytest.approx(2), pytest.approx(3))
    assert bbb["Age"] == 9 and bbb["AgeAhead"] == 9 and bbb["StopsLastLap"] == 0
    after = row(table, "BBB", 10)  # the car ahead has just come in
    assert after["StopsLastLap"] == 1 and after["AgeAhead"] == 0
    assert row(table, "CCC", 11)["MateStopped"] and not row(table, "CCC", 14)["MateStopped"]
    assert row(table, "CCC", 9)["NeedsOther"] and not row(table, "AAA", 12)["NeedsOther"]


def test_inputs_never_use_the_future():
    """Changing everything after a moment must leave the inputs at that moment alone."""
    laps = race()
    now = laps.loc[(laps["Driver"] == "BBB") & (laps["LapNumber"] == 14), "Time"].iloc[0]
    changed = laps.copy()
    later = changed["Time"] > now
    changed.loc[later, ["LapTime", "Time"]] += [7.0, 500.0]
    changed.loc[later, ["PitIn", "NewTyres"]] = False
    # Lap 15 starts late now, but the lap before it had already ended.
    before, after = (row(race_rows(t, [], TEAMS), "BBB", 14) for t in (laps, changed))
    known = [name for name in INPUTS if name != "AgeShare"]
    np.testing.assert_allclose(before[known].astype(float), after[known].astype(float))


def test_cautions_are_inputs_and_red_flags_are_left_out():
    laps = race()
    end = laps.loc[(laps["Driver"] == "AAA") & (laps["LapNumber"] == 5), "Time"].iloc[0]
    table = race_rows(laps, [("SC", end - 90, end + 100)], TEAMS)
    assert row(table, "AAA", 5)["SafetyCar"] and row(table, "AAA", 5)["CautionLaps"] == pytest.approx(1)
    assert not row(table, "AAA", 8)["SafetyCar"]
    red = race_rows(laps, [("RED", end + 1, end + 50)], TEAMS)
    assert not set(red.loc[red["Driver"] == "AAA", "Lap"]) & {3, 4, 5}  # a free tyre change was possible


def test_driving_through_the_pit_lane_is_not_a_stop():
    laps = race()
    through = laps["LapNumber"] == 25  # everyone follows the safety car through, on the same tyres
    laps.loc[through, "PitIn"] = True
    table = race_rows(laps, [], TEAMS)
    assert not table.loc[table["Lap"] >= 20, "Stop"].any()
    assert row(table, "AAA", 28)["Changes"] == 1 and row(table, "AAA", 28)["StopsLast3"] == 0


def test_stops_count_where_the_new_stint_starts_a_lap_early():
    """Garages past the finish line, as in Montreal, Melbourne and Monaco."""
    usual, early = (race_rows(race(early=n), [], TEAMS) for n in (0, 1))
    pd.testing.assert_series_equal(usual["Stop"], early["Stop"])
    pd.testing.assert_series_equal(usual["StopsLast3"], early["StopsLast3"])


def test_retiring_in_the_pits_is_not_a_stop():
    laps = race()
    laps = laps[(laps["Driver"] != "AAA") | (laps["LapNumber"] <= 10)]
    table = race_rows(laps, [], TEAMS)
    assert not table.loc[table["Driver"] == "AAA", "Stop"].any()


def test_track_periods_read_both_wordings():
    messages = pd.DataFrame({
        "date": [f"2026-05-01T13:0{i}:00+00:00" for i in range(5)],
        "message": ["SAFETY CAR DEPLOYED", "SAFETY CAR IN THIS LAP", "VSC DEPLOYED", "VSC ENDING", "RED FLAG"],
        "flag": [None, None, None, None, "RED"], "scope": [None] * 5,
    })
    assert [p[0] for p in track_periods(messages)] == ["SC", "VSC", "RED"]
    without_flag = messages.assign(flag=None).replace("RED FLAG", "RED FLAG - RACE SUSPENDED")  # as in 2026
    assert [p[0] for p in track_periods(without_flag)] == ["SC", "VSC", "RED"]


def test_age_rule_learns_when_tyres_are_changed():
    past = pd.DataFrame({"Compound": "SOFT", "Age": np.tile(np.arange(1, 31), 40)})
    stop = past["Age"].between(15, 19)
    chance = AgeRule().fit(past, stop).predict_proba(pd.DataFrame({"Compound": ["SOFT", "SOFT", "HARD"],
                                                                   "Age": [17, 3, 17]}))[:, 1]
    assert chance[0] > 0.7 and chance[1] < 0.1
    assert chance[2] == pytest.approx(stop.mean())  # nothing known about this tyre


def test_scores():
    stop, chance = pd.Series([True, False, True, False]), np.array([0.9, 0.8, 0.3, 0.1])
    assert caught(stop, chance) == 0.5  # two warnings, one right
    assert log_loss(stop, chance)[0] == pytest.approx(-np.log(0.9))


def test_every_method_learns_a_pattern_of_stops():
    rng = np.random.default_rng(0)
    seasons = [pd.concat([race_rows(race({d: int(s) for d, s in zip(STOPS, rng.integers(14, 18, 4))}), [], TEAMS)
                          for _ in range(12)], ignore_index=True) for _ in range(2)]
    past, later = (add_age_share(t, usual_stints(seasons[0])) for t in seasons)
    guess = log_loss(later["Stop"], np.full(len(later), past["Stop"].mean())).mean()
    for name, model in methods().items():
        chance = model.fit(past, past["Stop"]).predict_proba(later)[:, 1]
        assert log_loss(later["Stop"], chance).mean() < 0.85 * guess, name
