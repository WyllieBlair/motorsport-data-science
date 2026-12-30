"""Save what the interactive page needs: the learned checks, and half a minute of real traffic.

Usage: python export.py, after run.py has learned
"""

import json
import struct

import numpy as np
import pandas as pd

from racelab.canbus import BYTES
from racelab.intrusion import for_the_page
from run import CACHE, ROOT, alarms, split_road

PAGE = ROOT / "docs" / "fool-the-car"
START, LENGTH = 870, 28  # seconds into the test drive: one of the few half-minutes with no false alarm


def pack(log: pd.DataFrame, senders: list[int]) -> bytes:
    """Each message as its sender's place, the time since the last one in 10 microseconds, and only the bytes that changed."""
    place, last, clock, out = {s: i for i, s in enumerate(senders)}, {}, 0, bytearray()
    for time, sender, data in zip(np.round(log["Time"] * 1e5).astype(int), log["Id"], log[BYTES].to_numpy()):
        changed = data != last.get(sender, np.zeros(8, np.uint8))
        out += struct.pack("<BHB", place[sender], time - clock, sum(1 << i for i in np.flatnonzero(changed))) + data[changed].tobytes()
        last[sender], clock = data, time
    return bytes(out)


if __name__ == "__main__":
    rules, agreement = pd.read_pickle(CACHE / "learned.pkl")
    road = split_road()[1]
    clip = road[road["Time"].between(START, START + LENGTH)]
    clip = clip.assign(Time=clip["Time"] - clip["Time"].iloc[0]).reset_index(drop=True)
    assert not any(len(found) for found in alarms(rules, agreement, clip).values())
    learned = for_the_page(rules, agreement)
    (PAGE / "learned.json").write_text(json.dumps(learned, separators=(",", ":")), encoding="utf-8")
    (PAGE / "traffic.bin").write_bytes(pack(clip, learned["senders"]))
    print({p.name: p.stat().st_size for p in PAGE.iterdir()}, len(clip), "messages")
