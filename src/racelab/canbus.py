"""Read recordings of a car's internal network (the CAN bus) and mark the injected messages."""

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

LINE = re.compile(r"\((\d+\.\d+)\)\s+\S+\s+([0-9A-Fa-f]+)#([0-9A-Fa-f]*)(?:\s+([01])\b)?")
BYTES = [f"B{i}" for i in range(8)]


def read_log(path: Path) -> pd.DataFrame:
    """A candump recording: one row per message, with its time in seconds, sender id and eight bytes.

    A last column of 0 or 1, if the recording has one, marks the attack messages.
    """
    times, ids, data, labels = [], [], [], []
    with open(path, encoding="ascii", errors="replace") as lines:
        for line in lines:
            if found := LINE.match(line):
                times.append(float(found[1]))
                ids.append(int(found[2], 16))
                data.append(bytes.fromhex(found[3][:len(found[3]) // 2 * 2])[:8].ljust(8, b"\0"))
                labels.append(found[4] == "1")
    log = pd.DataFrame({"Time": times, "Id": ids})
    log[BYTES] = np.frombuffer(b"".join(data), dtype=np.uint8).reshape(-1, 8)
    log["Attack"] = labels
    log["Time"] -= log["Time"].iloc[0] if len(log) else 0
    return log


def matches(log: pd.DataFrame, pattern: str) -> np.ndarray:
    """Messages whose bytes fit a pattern such as XXXXXXFFXXXXXXXX, where X can be anything."""
    values = log[BYTES].to_numpy()
    fits = np.ones(len(log), dtype=bool)
    for place, digit in enumerate(pattern[:16]):
        if digit.upper() != "X":
            half = values[:, place // 2] >> 4 if place % 2 == 0 else values[:, place // 2] & 15
            fits &= half == int(digit, 16)
    return fits


def mark_attack(log: pd.DataFrame, target: int | None, pattern: str, start: float, end: float) -> pd.DataFrame:
    """Mark the injected messages from an attack's published id, bytes and times. No target means any id."""
    inside = log["Time"].between(start, end)
    hit = inside & matches(log, pattern)
    return log.assign(Attack=hit if target is None else hit & (log["Id"] == target))


def read_notes(path: Path) -> dict:
    """The notes that come with each recording, by recording name."""
    return json.loads(Path(path).read_text(encoding="utf-8"))
