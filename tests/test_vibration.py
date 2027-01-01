import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from racelab import vibration as vb

ROOT = Path(__file__).parents[1]


def made_up_bearing(length=400, new=50, fails_at=None, seed=0):
    """Vibration that rises with speed, and with damage once it begins."""
    rng = np.random.default_rng(seed)
    turning = np.column_stack([rng.uniform(1500, 3000, length), rng.uniform(2000, 4000, length)])
    x = rng.normal(0, 0.05, (length, 57)) + (turning[:, :1] - 2250) / 1500
    if fails_at:
        x[fails_at:] += np.linspace(0, 2, length - fails_at)[:, None]
    return vb.Bearing("made up", "none", np.arange(length) / 3, turning, x, new)


def test_a_knock_is_found_at_the_speed_it_was_made():
    rate, turns, order = 25600, 30, 8.5
    t = np.arange(rate) / rate
    knocks = np.exp(-400 * (t % (1 / (order * turns)))) * np.sin(2 * np.pi * 4000 * t)
    beats = vb.measure(knocks, rate, turns)[69:]
    assert vb.ORDERS[np.argmax(beats)] == order


def test_resampling_leaves_the_level_alone():
    t = np.arange(128000) / 128000
    tone = np.sin(2 * np.pi * 1000 * t)
    assert vb.measure(tone, 128000, 30)[64] == pytest.approx(np.log10(np.sqrt(0.5)), abs=0.001)


def test_fault_multiples_match_a_known_bearing():
    found = vb.fault_orders(9, 7.94, 39.04)  # SKF 6205, whose maker gives 3.585, 5.415 and 2.357
    assert found["outer"] == pytest.approx(3.585, abs=0.002) and found["inner"] == pytest.approx(5.415, abs=0.002)
    assert found["ball"] == pytest.approx(2.357, abs=0.003)


def test_speed_alone_does_not_sound_the_alarm_but_damage_does():
    healthy, failing = made_up_bearing(), made_up_bearing(fails_at=250)
    assert vb.alarm(vb.distance_score(vb.from_new(healthy)), 3.2, 50) is None
    assert 250 < vb.alarm(vb.distance_score(vb.from_new(failing)), 3.2, 50) < 330


def test_a_gap_in_the_data_cannot_silence_an_alarm():
    """A rig that gives no load once left every score at nothing, which looked like a missed fault."""
    saved = json.loads((ROOT / "docs" / "bearing-alarm" / "bearings.json").read_text(encoding="utf-8"))
    for b in saved["bearings"]:
        for method, held in b["methods"].items():
            assert max(held["line"]) > 0, (b["name"], method)


def test_an_alarm_never_uses_what_has_not_happened_yet():
    whole = made_up_bearing(fails_at=250)
    half = vb.Bearing("cut", "none", whole.minutes[:200], whole.turning[:200], whole.x[:200], whole.new)
    for score in (vb.level_score, lambda b: vb.distance_score(vb.from_new(b))):
        assert np.allclose(vb.smooth(score(whole))[:200], vb.smooth(score(half)))


def test_alarm_needs_five_in_a_row_after_the_start():
    score = np.zeros(60)
    score[:20] = 9  # still learning what is normal
    score[30:32] = 9  # a blip, too short to believe
    assert vb.alarm(score, 5, 20) is None or vb.alarm(score, 5, 20) >= 24
    score[:20], score[40:] = 0, 9
    assert vb.alarm(score, 5, 20) == 46  # two for the middle of five to rise, then five in a row


def test_verdicts():
    assert [vb.verdict(at, 100) for at in (10, 49, 50, 90, 91, None)] == ["early", "early", "useful", "useful", "late", "late"]


def test_networks_look_back_only_and_give_one_score_each():
    torch = pytest.importorskip("torch")
    from racelab.vibration_model import KINDS, Seen, Watcher

    learn = [Seen(made_up_bearing(150, seed=s)) for s in range(2)]
    whole = made_up_bearing(150, fails_at=100, seed=5)
    cut = vb.Bearing("cut", "none", whole.minutes[:120], whole.turning[:120], whole.x[:120], whole.new)
    cut_seen, whole_seen = Seen(cut), Seen(whole)
    cut_seen.turning = whole_seen.turning[:120]  # scaled by the mean speed
    for kind in KINDS:
        watcher = Watcher(kind, learn)
        score = watcher.score(whole_seen)
        assert score.shape == (150,) and np.isfinite(score).all()
        assert np.allclose(score[:120], watcher.score(cut_seen), atol=1e-4), kind
    assert torch.is_grad_enabled()


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_the_page_gives_the_tested_verdicts():
    page, results = ROOT / "docs" / "bearing-alarm", ROOT / "projects" / "37-failing-parts" / "results"
    script = f"""
      const {{ judge }} = await import({json.dumps((page / 'engine.js').as_uri())});
      const data = JSON.parse((await import('node:fs')).readFileSync({json.dumps(str(page / 'bearings.json'))}));
      console.log(JSON.stringify(Object.entries(data.limits).flatMap(([m, limit]) =>
        judge(data.bearings, m, limit).map(r => [m, r.b.name, r.verdict, r.found ? r.found.at / r.b.recordings : null]))));"""
    run = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    saved = pd.read_csv(results / "test.csv").set_index(["method", "bearing"])
    rows = json.loads(run.stdout)
    assert len(rows) == 54
    for method, name, verdict, used in rows:
        assert verdict == saved.verdict[method, name]
        assert used == pytest.approx(saved.life_used[method, name], abs=1e-4, nan_ok=True) if used else np.isnan(saved.life_used[method, name])
