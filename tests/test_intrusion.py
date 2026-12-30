import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from racelab.canbus import BYTES
from racelab.intrusion import Agreement, for_the_page, learn_rules, looks, separate, starts

ROOT = Path(__file__).parents[1]
GEAR, LIGHT, ECHO = 0x100, 0x200, 0x300


def drive(seed: int, seconds: int = 120) -> pd.DataFrame:
    """A made-up car. The light follows the gear, a third sender repeats the light, and each message carries a counter."""
    rng = np.random.default_rng(seed)
    changes = np.sort(rng.uniform(10, seconds, 8))
    rows = []
    for sender, period in ((GEAR, 0.02), (LIGHT, 0.01), (ECHO, 0.05)):
        time = np.arange(0, seconds, period) + rng.uniform(0, period / 10, round(seconds / period))
        on = np.searchsorted(changes, time) % 2
        data = np.zeros((len(time), 8), np.uint8)
        data[:, 0], data[:, 1] = np.arange(len(time)) % 256, {GEAR: 2 + 5 * on, LIGHT: 4 + 8 * on, ECHO: 64 * on}[sender]
        rows.append(pd.DataFrame(data, columns=BYTES).assign(Time=time, Id=sender))
    return pd.concat(rows).sort_values("Time", ignore_index=True)


def fake(log: pd.DataFrame, change, replace: bool, start: float = 60) -> pd.DataFrame:
    inside = (log["Id"] == LIGHT) & (log["Time"] >= start)
    fakes = change(log[inside].copy())
    kept = log[~inside] if replace else log
    return pd.concat([kept, fakes.assign(Time=fakes["Time"] + 0.001)]).sort_values("Time", ignore_index=True)


def flip_light(fakes):
    return fakes.assign(B1=fakes["B1"] ^ 8)


@pytest.fixture(scope="module")
def learned():
    drives = [drive(seed) for seed in range(6)]
    senders = np.unique(drives[0]["Id"])
    return learn_rules(drives), Agreement(senders).fit([looks(log, senders) for log in drives])


def found(learned, log):
    rules, agreement = learned
    return {"Timing": starts(rules.timing(log)), "Range": starts(rules.range(log)),
            "Agreement": starts(agreement.alarms(looks(log, agreement.senders)))}


def test_a_new_normal_drive_is_quiet(learned):
    assert not any(len(alarms) for alarms in found(learned, drive(20)).values())


def test_added_fakes_are_heard_too_often(learned):
    alarms = found(learned, fake(drive(20), flip_light, replace=False))["Timing"]
    assert alarms["Id"].tolist() == [LIGHT] and 60 < alarms["Time"][0] < 60.2


def test_impossible_values_are_out_of_range(learned):
    alarms = found(learned, fake(drive(20), lambda f: f.assign(B1=255), replace=True))
    assert alarms["Timing"].empty
    assert alarms["Range"][["Id", "Why"]].to_numpy().tolist() == [[LIGHT, "byte 1"]]


def test_only_agreement_catches_a_normal_value_at_the_wrong_moment(learned):
    alarms = found(learned, fake(drive(20), flip_light, replace=True))
    assert alarms["Timing"].empty and alarms["Range"].empty
    assert 60 < alarms["Agreement"]["Time"].min() < 65


def test_one_honest_witness_is_enough(learned):
    log = fake(drive(20), flip_light, replace=True)
    fooled = (log["Id"] == ECHO) & (log["Time"] >= 60)
    log.loc[fooled, "B1"] ^= 64
    assert not found(learned, log)["Agreement"].empty


def test_warnings_use_only_the_past(learned):
    log = fake(drive(20), flip_light, replace=True)
    early = log[log["Time"] < 80]
    for whole, part in zip(found(learned, log).values(), found(learned, early).values()):
        assert whole[whole["Time"] < 79.9].reset_index(drop=True).equals(part[part["Time"] < 79.9].reset_index(drop=True)) or whole.empty


def test_an_alarm_that_keeps_sounding_counts_once():
    assert separate(np.arange(0, 300, 10)).tolist() == [0]
    assert separate(np.array([0, 5, 100, 130])).tolist() == [0, 100]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
@pytest.mark.parametrize("replace", [False, True])
def test_the_page_raises_the_same_alarms(learned, replace):
    log = fake(drive(20), lambda f: flip_light(f).assign(B2=9), replace)
    log = pd.concat([log, pd.DataFrame({"Time": [90, 90.1, 90.2], "Id": 0x555}).reindex(columns=log.columns, fill_value=0)])
    log = log.sort_values("Time", ignore_index=True).astype({b: np.uint8 for b in BYTES})
    messages = [[t, int(i), d] for t, i, d in zip(log["Time"], log["Id"], log[BYTES].to_numpy().tolist())]
    run = subprocess.run(["node", str(ROOT / "projects" / "24-car-network-attacks" / "compare.mjs")], capture_output=True, text=True,
                         input=json.dumps({"messages": messages, "learned": for_the_page(*learned)}))
    assert run.returncode == 0, run.stderr
    page = json.loads(run.stdout)
    for check, alarms in found(learned, log).items():
        ours = sorted((int(i), why, round(t, 2)) for t, i, why in zip(alarms["Time"], alarms["Id"], alarms["Why"]))
        theirs = sorted((a["id"], a["why"], round(a["time"], 2)) for a in page[check])
        assert [o[:2] for o in ours] == [t[:2] for t in theirs], check
        assert [o[2] for o in ours] == pytest.approx([t[2] for t in theirs], abs=0.11), check
    assert page["Timing"] and page["Range"] and page["Agreement"]
