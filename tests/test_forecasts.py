"""Checks on how the 2027 forecasts are scored, with made-up races."""

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.append(str(Path(__file__).parents[1] / "projects" / "23-control-room" / "forecasts"))
import score  # noqa: E402

RESULT = pd.DataFrame({"Driver": ["AAA", "BBB", "CCC", "DDD"], "Position": [2, 1, 3, None],
                       "Finished": [True, True, True, False]})


def forecast(circuit, made):
    cars = [{"driver": d, "grid": i, "mean": float(i), "low": i, "high": i + 1, "podium": p}
            for i, (d, p) in enumerate([("AAA", 1.0), ("DDD", 1.0), ("BBB", 1.0), ("CCC", 1.0)], 1)]
    return {"race": f"2027 {circuit}", "made": made, "starts": "2027-03-14T15:00:00+00:00", "cars": cars,
            "orders": ["ABCD"] * 8 + ["BACD"] * 2}


def test_only_finishers_are_ranked_but_a_podium_that_retires_still_costs():
    found = score.score_before(forecast("Here", "2027-03-13T00:00:00+00:00"), RESULT)
    assert found["PlacesOut"] == pytest.approx(2 / 3) and found["Cars"] == 3
    assert found["PodiumError"] == pytest.approx(1 / 4)
    assert found["InRange"] == pytest.approx(1 / 3)  # only CCC, third of the three that finished


def test_a_race_with_no_forecast_or_a_late_one_is_missed(tmp_path, monkeypatch):
    (tmp_path / "2027").mkdir()
    for circuit, made in (("Here", "2027-03-13T00:00:00+00:00"), ("Late", "2027-03-14T16:00:00+00:00")):
        (tmp_path / "2027" / f"{circuit}-before.json").write_text(json.dumps(forecast(circuit, made)))
    monkeypatch.setattr(score.openf1, "race_result", lambda *_: RESULT)
    table = score.before(2027, ["Here", "Late", "Never"], tmp_path)
    assert table["Forecast"].tolist() == ["made", "missed", "missed"]
    assert table["PlacesOut"].notna().tolist() == [True, False, False]
