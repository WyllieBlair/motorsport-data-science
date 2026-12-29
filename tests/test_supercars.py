"""Checks on a small page laid out like Wikipedia's season pages."""

import pytest

from racelab import supercars
from racelab.supercars import grid, operator, rounds_of, season

CIRCUITS = ["ADE", "BAT", "SUR", "SYD", "HID", "TOW", "SAN", "PHI", "BAR", "WIN", "QLD"]
DRIVERS = [f"Driver {c}" for c in "ABCDEFGHIJKLMNOPQRST"]


def page() -> str:
    cars = "".join(f"<tr><td>{'Ford' if i % 2 else 'Holden'}</td><td>Team {i}</td><td>{i}</td><td>{d}<sup>[3]</sup></td>"
                   "<td>All</td></tr>" for i, d in enumerate(DRIVERS[1:], 1))
    moved = ('<tr><td rowspan="2">Ford</td><td>Old Team</td><td>50</td><td rowspan="2">Driver A</td><td>1–5</td></tr>'
             "<tr><td>New Team (FPR)</td><td>50</td><td>6–11</td></tr>")
    head = "<tr><th>Manufacturer</th><th>Team</th><th>No.</th><th>Driver name</th><th>Rounds</th></tr>"
    codes = "".join(f'<th colspan="{2 if c == "ADE" else 1}">{c}</th>' for c in CIRCUITS)
    rows = ""
    for i, d in enumerate(DRIVERS):
        finishes = [str(i + 1)] * 12
        finishes[2] = str(i // 2 + 1)  # Bathurst: two drivers to a car
        if i == 19:
            finishes[0] = "Ret"
        rows += f"<tr><td>{i + 1}</td><td>{d}</td><td>{i}</td>{''.join(f'<td>{f}</td>' for f in finishes)}<td>9</td></tr>"
    return (f'<table class="wikitable">{head}{moved}{cars}</table><table class="wikitable">'
            f"<tr><th>Pos.</th><th>Driver</th><th>No.</th>{codes}<th>Pts.</th></tr>{rows}</table>")


@pytest.fixture
def results(monkeypatch):
    monkeypatch.setattr(supercars, "season_page", lambda year: page())
    return season(2020)


def test_merged_cells_fill_every_place_they_cover():
    from lxml import html
    table = html.fromstring('<table><tr><td rowspan="2">a</td><td colspan="2">b</td></tr><tr><td>c</td><td>d</td></tr></table>')
    assert grid(table) == [["a", "b", "b"], ["a", "c", "d"]]


def test_a_driver_who_moves_team_is_matched_by_round(results):
    teams = results[results["Driver"] == "Driver A"].set_index("Round")["Team"]
    assert teams[3] == "Old Team" and teams[6] == "Tickford Racing"


def test_retirements_and_shared_cars_are_left_out(results):
    assert "BAT" not in set(results["Circuit"])
    assert results["Race"].nunique() == 11
    assert (results["Driver"] == "Driver T").sum() == 10


def test_every_car_gets_a_make(results):
    assert set(results["Make"]) == {"Ford", "GM"}


def test_names_and_rounds():
    assert operator("Rod Nash Racing (PRA)") == "Tickford Racing"
    assert operator("Briggs Motorsport 8\nTriple Eight Race Engineering 5") == "Triple Eight Race Engineering"
    assert operator("Team 18") == "Team 18"
    assert rounds_of("1-3, 11", 14) == {1, 2, 3, 11} and rounds_of("All", 2) == {1, 2}


def test_retired_cars_are_included_on_request(monkeypatch):
    monkeypatch.setattr(supercars, "season_page", lambda year: page())
    with_retired = season(2020, retired=True)
    retired = with_retired[with_retired["Place"].isna()]
    assert retired["Driver"].tolist() == ["Driver T"] and retired["Make"].tolist() == ["Ford"]


def test_qualifying_uses_each_cars_own_session():
    head = "<tr><th>Pos</th><th>No</th><th>Name</th><th>Part 2</th><th>Part 1</th></tr>"
    rows = "<tr><td>1</td><td>6</td><td>A</td><td>2:07.5</td><td></td></tr><tr><td>2</td><td>05</td><td>B</td><td></td><td>2:09.0</td></tr>"
    times = supercars.bathurst_qualifying(f'<table class="wikitable">{head}{rows}</table>')
    assert times == {"6": 127.5, "05": 129.0}
