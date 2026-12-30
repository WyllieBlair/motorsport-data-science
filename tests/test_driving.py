"""Checks on made-up laps where every braking point, pick-up and correction is known."""

import io
import json
from urllib.error import HTTPError

import numpy as np
import pandas as pd
import pytest
from made_up_laps import BEST, LENGTH, PEAK, RATE, RELEASE, lap_file, varied

from racelab import garage61
from racelab.driving import MEASURES, corners, dips, habits, load, load_all, measure_all, summary


@pytest.fixture(scope="module")
def driven(tmp_path_factory):
    folder = tmp_path_factory.mktemp("laps")
    truth, files = varied()
    paths = {}
    for i, table in enumerate(files):
        paths[folder / f"{i}.csv"] = None
        table.to_csv(folder / f"{i}.csv", index=False)
    loaded = [load(p) for p in paths]
    order = np.argsort([lap.seconds for lap in loaded])
    laps = load_all(paths)
    return [truth[i] for i in order], laps, measure_all(laps, corners(laps))


def known(truth, name):
    return np.array([[c[name] for c in lap] for lap in truth]).ravel()


def test_finds_every_corner_and_no_more(driven):
    places = corners(driven[1])
    assert places["Slowest"].to_numpy() == pytest.approx([c["apex"] for c in BEST], abs=5)
    assert (places["Start"].iloc[1:].to_numpy() == places["End"].iloc[:-1].to_numpy()).all()


def test_recovers_what_the_driver_did(driven):
    truth, _, table = driven
    # The typical slowest point is known to within a grid step or two.
    assert table["BrakePoint"].to_numpy() == pytest.approx(known(truth, "brake"), abs=3)
    assert table["MinSpeed"].to_numpy() == pytest.approx(3.6 * known(truth, "slowest"), abs=1.5)
    assert table["BrakePeak"].to_numpy() == pytest.approx(100 * PEAK, abs=2)
    pick_up = known(truth, "pickup") + 0.1 * (known(truth, "full") - known(truth, "pickup"))
    assert table["PickUp"].to_numpy() == pytest.approx(pick_up, abs=3)
    assert list(table["Corrections"]) == [len(c["corrections"]) for lap in truth for c in lap]
    assert (table["Lifts"] == 0).all()


def test_corner_times_add_up_to_the_lap(driven):
    _, laps, table = driven
    total = table.groupby("Lap")["Time"].sum().to_numpy()
    assert total == pytest.approx(sorted(lap.seconds for lap in laps), abs=0.1)


def test_braking_earlier_than_usual_is_not_cut_off(tmp_path):
    paths = {}
    for i in range(6):
        lap = [c | {"brake": c["brake"] + (40 if i == 5 else 0)} for c in BEST]
        paths[tmp_path / f"{i}.csv"] = None
        lap_file(lap).to_csv(tmp_path / f"{i}.csv", index=False)
    laps = load_all(paths)
    longest = measure_all(laps, corners(laps)).groupby("Corner")["BrakePoint"].max()
    assert longest.to_numpy() == pytest.approx([c["brake"] + 40 for c in BEST], abs=3)


def test_brake_release_and_lifts(tmp_path):
    lap = [c | {"lifts": [c["full"] + 25]} for c in BEST]
    paths = {tmp_path / f"{i}.csv": None for i in range(5)}
    for path in paths:
        lap_file(lap).to_csv(path, index=False)
    laps = load_all(paths)
    table = measure_all(laps, corners(laps))
    assert (table["Lifts"] == 1).all()
    c, row = BEST[0], table.iloc[0]
    entry = np.interp(laps[0].distance.searchsorted(c["apex"] - c["brake"]), range(len(laps[0].speed)), laps[0].speed)
    ease = c["brake"] * RELEASE
    x = np.linspace(0.9 * ease, 0.05 / PEAK * ease, 2000)
    speed = np.sqrt(c["slowest"] ** 2 + (entry**2 - c["slowest"] ** 2) * x / c["brake"])
    assert row["BrakeRelease"] == pytest.approx(np.sum(-np.diff(x) / speed[1:]), abs=0.05)


def test_downshift_blips_are_not_a_throttle_pick_up(tmp_path):
    """Real laps show the throttle opening briefly at each downshift, while still braking."""
    paths = {tmp_path / f"{i}.csv": None for i in range(5)}
    table = lap_file(BEST)
    for c in BEST:
        table.loc[(table["LapDistPct"] * LENGTH - c["apex"] + c["brake"] / 2).abs() < 2, "Throttle"] = 0.75
    for path in paths:
        table.to_csv(path, index=False)
    laps = load_all(paths)
    first = measure_all(laps, corners(laps)).iloc[:3]
    pick_up = [c["pickup"] + 0.1 * (c["full"] - c["pickup"]) for c in BEST]
    assert first["PickUp"].to_numpy() == pytest.approx(pick_up, abs=3)


def test_habits_find_what_costs_time(driven):
    table = driven[2].assign(Session=1, Fuel=np.nan)
    found = habits(table).set_index(["Measure", "Corner"])
    assert (found.loc["MinSpeed", "Seconds"] < 0).all()  # quicker through the corner, less time
    noise = habits(table.assign(BrakePeak=np.random.default_rng(1).normal(80, 5, len(table))))
    noise = noise[noise["Measure"] == "BrakePeak"]
    assert ((noise["Low"] < 0) & (noise["High"] > 0)).all()


def test_habits_ignore_fuel_and_session():
    rng = np.random.default_rng(0)
    fuel, session, late = rng.uniform(5, 40, 60), np.repeat([1, 2], 30), rng.normal(0, 5, 60)
    empty = dict.fromkeys(MEASURES, np.nan)
    table = pd.DataFrame({**empty, "Corner": 1, "Session": session, "Fuel": fuel, "FullThrottle": late,
                          "MinSpeed": 100 - 0.2 * fuel + 9 * session + rng.normal(0, 0.5, 60),
                          "Time": 10 + 0.02 * fuel + session + 0.01 * late + rng.normal(0, 0.01, 60)})
    found = habits(table).set_index("Measure")
    assert found.loc["FullThrottle", "Seconds"] == pytest.approx(0.05, abs=0.015)
    assert found.loc["MinSpeed", "Low"] < 0 < found.loc["MinSpeed", "High"]


def test_spread_matches_how_much_the_driver_varied(driven):
    table = summary(driven[2])
    spread = np.array([[c["brake"] for c in lap] for lap in driven[0]]).std(axis=0, ddof=1)
    assert table["BrakePointSpread"].to_numpy() == pytest.approx(spread, abs=0.8)
    assert (table["WithinReach"] >= 0).all()


def test_small_wobbles_are_not_counted():
    assert dips(np.array([1.0, 0.95, 1.0, 0.97, 1.0]), 0.1) == 0
    assert dips(np.array([1.0, 0.8, 1.0, 0.7]), 0.1) == 1  # the second dip never recovers


def test_rate_comes_from_gps_or_the_known_lap_time(tmp_path):
    table = lap_file(BEST)
    table.iloc[::2].to_csv(tmp_path / "half.csv", index=False)
    assert load(tmp_path / "half.csv").seconds == pytest.approx(len(table) / RATE, rel=0.01)
    table.to_csv(tmp_path / "full.csv", index=False)
    assert load(tmp_path / "full.csv", seconds=70.0).time[-1] == pytest.approx(70, abs=0.05)


def test_percent_units_read_the_same(tmp_path):
    table = lap_file(BEST)
    table.to_csv(tmp_path / "a.csv", index=False)
    table.assign(Brake=100 * table["Brake"], Throttle=100 * table["Throttle"],
                 LapDistPct=100 * table["LapDistPct"]).to_csv(tmp_path / "b.csv", index=False)
    a, b = load(tmp_path / "a.csv"), load(tmp_path / "b.csv")
    assert np.allclose(a.brake, b.brake) and np.allclose(a.distance, b.distance)


def test_a_stray_sample_from_the_next_lap_is_dropped(tmp_path):
    table = lap_file(BEST)
    pd.concat([table, table.iloc[[0]]]).to_csv(tmp_path / "wrapped.csv", index=False)
    table.to_csv(tmp_path / "plain.csv", index=False)
    wrapped, plain = load(tmp_path / "wrapped.csv"), load(tmp_path / "plain.csv")
    assert np.allclose(wrapped.distance, plain.distance)


def test_unusable_files_are_left_out(tmp_path):
    table = lap_file(BEST)
    table.assign(PositionType=np.where(table.index == 900, 1, 3)).to_csv(tmp_path / "pit.csv", index=False)
    table.iloc[:2000].to_csv(tmp_path / "part.csv", index=False)
    assert load(tmp_path / "pit.csv") is None
    assert load(tmp_path / "part.csv") is None
    table.drop(columns="Brake").to_csv(tmp_path / "missing.csv", index=False)
    with pytest.raises(ValueError, match="Brake"):
        load(tmp_path / "missing.csv")


def test_running_wide_loses_only_that_corner(tmp_path):
    paths = {tmp_path / f"{i}.csv": None for i in range(5)}
    for i, path in enumerate(paths):
        table = lap_file(BEST)
        wide = (i == 0) & table["LapDistPct"].between(0.45, 0.46)
        table.assign(PositionType=np.where(wide, 4, 3)).to_csv(path, index=False)
    laps = load_all(paths)
    table = measure_all(laps, corners(laps))
    assert list(table.groupby("Corner")["Time"].count()) == [5, 4, 5]
    assert list(summary(table)["Laps"]) == [5, 4, 5]


def test_only_the_drivers_own_laps_from_the_quickest_sessions_are_fetched(tmp_path, monkeypatch):
    def lap(name, session, seconds=90.0, **changes):
        return {"id": name, "event": "e", "session": session, "track": 1, "car": 2, "startTime": f"2026-02-0{session}",
                "lapTime": seconds, "canViewTelemetry": True, "fuelLevel": 20.0} | changes

    asked = []
    replies = {
        "tracks": {"items": [{"id": 1, "name": "Mount Panorama", "platform": "iracing"}]},
        "cars": {"items": [{"id": 2, "name": "Supercar", "platform": "iracing"}]},
        "laps": {"items": [*(lap(f"slow{i}", 1, 95.0) for i in range(5)), *(lap(f"few{i}", 2, 80.0) for i in range(4)),
                           *(lap(f"good{i}", 3) for i in range(5)), lap("mistake", 3, 99.0),
                           lap("part", 3, incomplete=True)]},
    }

    def reply(path, **params):
        asked.append((path, params))
        return b"csv" if path.endswith("/csv") else json.dumps(replies[path]).encode()

    monkeypatch.setattr(garage61, "request", reply)
    monkeypatch.setattr(garage61, "CACHE", tmp_path)
    monkeypatch.setattr(garage61.time, "sleep", lambda s: None)
    both = garage61.fetch("panorama", "supercar")
    assert [s["Date"] for s in both] == ["2026-02-03", "2026-02-01"]
    assert [p.stem for p in both[0]["Files"]] == [f"good{i}" for i in range(5)]
    assert dict(asked)["laps"]["drivers"] == "me"
    before = len(asked)
    garage61.fetch("panorama", "supercar", sessions=1)
    assert len(asked) == before + 3  # laps already kept are not downloaded again


def test_a_refused_request_does_not_show_the_token(monkeypatch):
    def refuse(call, timeout):
        assert call.unredirected_hdrs["Authorization"] == "Bearer made-up"
        assert "Authorization" not in call.headers
        raise HTTPError(call.full_url, 403, "Forbidden", {}, io.BytesIO())

    monkeypatch.setenv("GARAGE61_TOKEN", "made-up")
    monkeypatch.setattr(garage61, "urlopen", refuse)
    with pytest.raises(PermissionError) as error:
        garage61.request("me")
    assert "made-up" not in str(error.value)


@pytest.mark.parametrize("lap", ["../../escaped", "/tmp/escaped", "a/b", ""])
def test_a_lap_id_cannot_lead_to_another_folder(monkeypatch, tmp_path, lap):
    monkeypatch.setattr(garage61, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(garage61, "request", lambda path: pytest.fail("asked for it"))
    with pytest.raises(ValueError, match="unexpected lap id"):
        garage61.download(lap)
