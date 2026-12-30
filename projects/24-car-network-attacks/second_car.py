"""Repeat the test on another car: learn on two days, then count false alarms and added attacks on a third.

The recordings are the CAN-MIRGU dataset (CC BY 4.0, https://archive.ics.uci.edu/dataset/1035).
The archive's copy was damaged when it was downloaded on 30 December 2026: its first 180 MB, which
hold every attack, were blank. Three whole days of normal driving survived. Put them in
data/can/mirgu/, so that data/can/mirgu/Benign_day2_file2.log exists.

Its own attacks are lost, so attacks are added here by code: one bit, chosen at random, held
at the wrong value for 20 seconds.

Usage: python second_car.py           # learns first, which takes several minutes
       python second_car.py --saved   # tests what the last run learned
"""

import sys

import numpy as np
import pandas as pd

from racelab.canbus import BYTES, read_log
from racelab.intrusion import Agreement, learn_rules, looks, separate
from run import CHECKS, HERE, ROOT, alarms

DATA, CACHE = ROOT / "data" / "can" / "mirgu", ROOT / "data" / "can" / "cache"
LEARN, TEST = ("Benign_day2_file2", "Benign_day5_file1"), "Benign_day6_file1"
PIECE = 1500  # seconds: long recordings are cut into pieces this long, each treated as a drive
CLIP, START, HOLD = 60, 30, 20  # seconds: length of each clip, when its attack begins, and how long it lasts
ATTACKS = 200
RATE = 5  # messages a second a sender needs to be a target


def recording(name: str) -> pd.DataFrame:
    saved = CACHE / f"{name}.pkl"
    if not saved.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        read_log(DATA / f"{name}.log").to_pickle(saved)
    return pd.read_pickle(saved)


def cut(log: pd.DataFrame, length: float) -> list[pd.DataFrame]:
    """Pieces of a recording, each starting at zero. A short last piece is dropped."""
    edges = np.searchsorted(log["Time"].to_numpy(), np.arange(0, log["Time"].iloc[-1], length))
    pieces = [log.iloc[a:b] for a, b in zip(edges, edges[1:])]
    return [p.assign(Time=p["Time"] - p["Time"].iloc[0]).reset_index(drop=True) for p in pieces if len(p)]


def hold_bit(log: pd.DataFrame, sender: int, bit: int, replace: bool) -> pd.DataFrame:
    """Hold one bit at the opposite of its value when the attack starts, in place of the sender or beside it."""
    inside = (log["Id"] == sender) & log["Time"].between(START, START + HOLD)
    byte, mask = BYTES[bit // 8], np.uint8(128 >> bit % 8)
    fakes = log[inside].copy()
    on = fakes[byte].iloc[0] & mask
    fakes[byte] = fakes[byte] & ~mask if on else fakes[byte] | mask
    if replace:
        return pd.concat([log[~inside], fakes]).sort_values("Time", ignore_index=True)
    return pd.concat([log, fakes.assign(Time=fakes["Time"] + 0.0005)]).sort_values("Time", ignore_index=True)


def added_attacks(rules, agreement, log: pd.DataFrame) -> pd.DataFrame:
    """Attacks on bits picked at random from every bit that ever changes, whether or not a check covers it."""
    rng = np.random.default_rng(0)
    clips = [clip for clip in cut(log, CLIP) if clip["Time"].diff().max() < 1 and clip["Time"].iloc[-1] > CLIP - 1]  # skip breaks in the recording
    rate = log["Id"].value_counts() / log["Time"].iloc[-1]
    moving = {}
    for sender in sorted(rate[rate >= RATE].index):
        data = np.unpackbits(log.loc[log["Id"] == sender, BYTES].to_numpy(), axis=1)
        flips = np.count_nonzero(np.diff(data, axis=0), axis=0) / len(data)
        slow = np.flatnonzero((flips > 0) & (flips * rate[sender] < 0.2))  # a counter or checksum gives itself away
        if len(slow):
            moving[sender] = slow
    rows = []
    for i in range(ATTACKS):
        sender = int(rng.choice(list(moving)))
        bit = int(rng.choice(moving[sender]))
        speaking = [c for c in clips if ((c["Id"] == sender) & c["Time"].between(START, START + HOLD)).sum() > RATE * HOLD / 2]
        clip = speaking[rng.integers(len(speaking))]
        for way in ("Adds", "Replaces"):
            row = {"Sender": f"{sender:03X}", "Bit": bit, "Way in": way,
                   "Learned": any(sender == agreement.senders[b // 64] and bit == b % 64 for b, _ in agreement.pairs)}
            for check, found in alarms(rules, agreement, hold_bit(clip, sender, bit, way == "Replaces")).items():
                named = (found["Id"] == sender) | found["Why"].astype(str).str.endswith(f"against {sender:03X}")
                hits = found.loc[named & found["Time"].between(START, START + HOLD), "Time"]
                row[check] = hits.min() - START if len(hits) else np.inf
            rows.append(row)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    if not DATA.exists():
        sys.exit(__doc__)
    saved = CACHE / "second.pkl"
    if "--saved" not in sys.argv:
        normal = [piece for name in LEARN for piece in cut(recording(name), PIECE)]
        senders = np.unique(normal[0]["Id"])
        pd.to_pickle((learn_rules(normal), Agreement(senders).fit([looks(log, senders) for log in normal])), saved)
    rules, agreement = pd.read_pickle(saved)
    print(f"{len(agreement.wanted)} bits predicted, {len(agreement.pairs)} witness pairs trusted, timing level {rules.hurry:.2f}")

    log = recording(TEST)
    found, gaps = alarms(rules, agreement, log), log["Time"].diff()
    normal = {"Recording": TEST, "Minutes": gaps[gaps < 1].sum() / 60} | {check: len(separate(found[check]["Time"])) for check in CHECKS}
    normal["Any"] = len(separate(pd.concat([f["Time"] for f in found.values()])))
    pd.DataFrame([normal]).round(3).to_csv(HERE / "results" / "second-car-normal.csv", index=False)
    print(normal)

    attacks = added_attacks(rules, agreement, log)
    attacks.round(3).to_csv(HERE / "results" / "second-car-attacks.csv", index=False)
    caught = attacks[list(CHECKS)].lt(np.inf)
    print(caught.assign(Any=caught.any(axis=1), Way=attacks["Way in"], Learned=attacks["Learned"]).groupby(["Way", "Learned"]).agg(["mean", "size"]).round(3).to_string())
