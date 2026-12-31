import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from racelab import unfold
from racelab.unfold import CARS, INPUTS, ON, OUT, PIT, Race, sequence

LAPS, N = 12, 6


def made_up(seed: int = 0) -> Race:
    dice = np.random.default_rng(seed)
    seconds = 90 + np.arange(N) * 0.3 + dice.normal(0, 0.4, (LAPS, N))
    event = np.full((LAPS, N), ON)
    for car, lap in enumerate([5, 6, 4, 7, 5, 6]):
        event[lap, car] = PIT
        seconds[lap + 1, car] += 20
    event[8, 4], event[9:, 4], seconds[8:, 4] = OUT, -1, np.nan
    return Race(1, 2023, "Made up", "nowhere", [f"d{i}" for i in range(N)], ["t"] * N, 85.0, np.arange(N) * 0.002,
                np.full(N, 0.5), np.full(N, 0.5), seconds, event)


def test_inputs_do_not_use_the_future():
    race, other = made_up(), made_up()
    other.seconds[7:] += 3
    other.event[7:, 0] = PIT
    a, b = sequence(race), sequence(other)
    assert np.array_equal(a["x"][:8], b["x"][:8])
    assert np.array_equal(a["order"][:8], b["order"][:8])
    assert not np.array_equal(a["x"][8], b["x"][8])


def test_a_car_knows_only_the_cars_ahead_on_the_same_lap():
    race, other = made_up(), made_up()
    order = sequence(race)["order"][5]
    other.seconds[5, order[3]] += 2
    a, b = sequence(race)["late"][5], sequence(other)["late"][5]
    assert np.array_equal(a[:4], b[:4])
    assert not np.array_equal(a[4], b[4])


def test_lap_times_survive_the_round_trip():
    race = made_up()
    kept = sequence(race)
    assert kept["x"].shape == (LAPS, CARS, len(INPUTS))
    assert np.isfinite(kept["x"]).all() and np.isfinite(kept["late"]).all()
    assert (kept["event"] == PIT).sum() == 6 and (kept["event"] == OUT).sum() == 1
    assert ((kept["bin"] >= 0).sum()) == np.isfinite(race.seconds).sum()
    ratios = np.array([-0.0205, 0.0005, 0.3])
    k = unfold.to_bin(ratios)
    assert (unfold.EDGES[k] <= ratios).all() and (ratios < unfold.EDGES[k + 1]).all()


def small_model():
    torch = pytest.importorskip("torch")
    from racelab import unfold_model as um
    torch.manual_seed(0)
    model = um.RaceModel(um.Shape(width=16, heads=2, blocks=2, write_blocks=1, circuits=3)).eval()
    # Louder starting weights, so that every input has a visible effect.
    with torch.no_grad():
        for p in model.parameters():
            p.mul_(4)
    return torch, um, model


def test_simulator_gives_the_same_chances_as_training():
    """A simulated race, read back as if it were real, is as likely as the simulator said it was."""
    torch, um, model = small_model()
    race = made_up()
    start = 3
    with torch.no_grad():
        model.time_head[-1].bias[(torch.arange(unfold.BINS) - unfold.BINS // 2).abs() > 25] = -50
        model.event_head.bias.copy_(torch.tensor([3.0, 0.0, -1.0]))
    played = um.simulate(model, race, 1, start, copies=3, seed=1)
    for i in range(3):
        event, seconds = played["event"][i], played["seconds"][i]
        again = Race(**{**vars(race), "seconds": seconds, "event": event})
        batch = um.collate([sequence(again)], [1])
        with torch.no_grad():
            events, passing, times = model(batch)
        known, timed = batch["event"][0] >= 0, batch["bin"][0] >= 0
        total = np.zeros((LAPS, CARS))
        total += torch.where(known, events[0].log_softmax(-1).gather(-1, batch["event"][0].clamp(min=0)[..., None])[..., 0], 0).numpy()
        total += torch.where(timed, times[0].log_softmax(-1).gather(-1, batch["bin"][0].clamp(min=0)[..., None])[..., 0], 0).numpy()
        side = batch["passed"][0]
        total += torch.where(side >= 0, torch.nn.functional.logsigmoid(passing[0] * (2 * side - 1)), 0).numpy()
        by_car = np.zeros((LAPS, CARS))
        np.put_along_axis(by_car, batch["order"][0].numpy(), total, 1)
        # Laps begun after the flag are taken out, so compare up to the first of those.
        cut = ((event < 0) & (played["likely"][i] != 0)).any(1)
        end = int(np.argmax(cut)) if cut.any() else LAPS
        assert end - start >= 4
        assert np.allclose(by_car[start:end, :N], played["likely"][i, start:end], atol=1e-3)


def test_calls_fix_the_stops():
    _, um, model = small_model()
    played = um.simulate(model, made_up(), 1, 3, copies=12, calls={0: 8})
    stopped = played["event"][:, 3:8, 0] == PIT
    assert not stopped[:, :4].any()
    got_there = np.isfinite(played["seconds"][:, 6, 0])
    assert got_there.any() and stopped[got_there, 4].all()


def test_finishing_order():
    um = pytest.importorskip("racelab.unfold_model")
    seconds = np.full((1, 3, 4), 90.0)
    seconds[0, :, 1] = 89          # wins
    seconds[0, :, 2] = 134         # a lap down
    seconds[0, 2, 3] = np.nan      # retires
    event = np.zeros((1, 3, 4), int)
    event[0, 2, 3] = OUT
    got = um.finish(seconds, event)
    assert got["place"][0].tolist() == [2, 1, 3, 4]
    assert np.isfinite(got["seconds"][0, :, 2]).sum() == 2
    assert got["out"][0].tolist() == [False, False, False, True]


def test_the_browser_agrees_with_python():
    if shutil.which("node") is None:
        pytest.skip("needs Node")
    script = Path(__file__).parents[1] / "projects" / "33-race-transformer" / "engine.test.mjs"
    run = subprocess.run(["node", "--test", str(script)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
