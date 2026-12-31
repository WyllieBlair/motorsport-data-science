"""Learn normal traffic on a car's internal network, then test the checks on attacks and drives kept aside.

The recordings are the ROAD dataset (CC BY 4.0, https://zenodo.org/records/10462796).
Download road.zip and unpack it into data/can/, so that data/can/road/attacks/ exists.

Usage: python run.py           # learns first, which takes a few minutes
       python run.py --saved   # tests what the last run learned
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.charts import BLUE, INK, PALE, PAPER, WHITE
from racelab.canbus import mark_attack, read_log, read_notes
from racelab.intrusion import Agreement, learn_rules, looks, separate, starts

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
DATA, CACHE = ROOT / "data" / "can" / "road", ROOT / "data" / "can" / "cache"
ROAD = "ambient_highway_street_driving_long"  # one long drive: the first 60% to learn from, the rest to test on
LEARN = ("ambient_dyno_drive_basic_long", "ambient_dyno_exercise_all_bits", "ambient_dyno_reverse", "ambient_dyno_drive_extended_long",
         "ambient_dyno_idle_radio_infotainment", "ambient_dyno_drive_winter", "ambient_dyno_drive_extended_short",
         "ambient_dyno_drive_radio_infotainment")
TEST = ("ambient_dyno_drive_basic_short", "ambient_dyno_drive_benign_anomaly", "ambient_highway_street_driving_diagnostics")
SHARE = 0.6
PART, NONE = "#a9b1f5", PALE  # caught in some of the recordings, and in none
CHECKS = ("Timing", "Range", "Agreement")
KINDS = {"correlated_signal": "Fake wheel speeds", "max_speedometer": "Fake top speed", "max_engine_coolant_temp": "Fake engine temperature",
         "reverse_light_on": "Reverse light on", "reverse_light_off": "Reverse light off", "fuzzing": "Random messages",
         "accelerator_attack_drive": "Accelerator takeover", "accelerator_attack_reverse": "Accelerator takeover"}


def recording(name: str) -> pd.DataFrame:
    """One recording, kept as a table after the first read."""
    saved = CACHE / f"{name}.pkl"
    if not saved.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        read_log(DATA / ("ambient" if name.startswith("ambient") else "attacks") / f"{name}.log").to_pickle(saved)
    return pd.read_pickle(saved)


def split_road() -> tuple[pd.DataFrame, pd.DataFrame]:
    road = recording(ROAD)
    cut = road["Time"].iloc[-1] * SHARE
    later = road[road["Time"] >= cut]
    return road[road["Time"] < cut], later.assign(Time=later["Time"] - cut).reset_index(drop=True)


def learn() -> tuple:
    normal = [recording(name) for name in LEARN] + [split_road()[0]]
    senders = np.unique(normal[0]["Id"])
    return learn_rules(normal), Agreement(senders).fit([looks(log, senders) for log in normal])


def alarms(rules, agreement, log: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Every alarm from each check, once, as it starts."""
    return {"Timing": starts(rules.timing(log)), "Range": starts(rules.range(log)),
            "Agreement": starts(agreement.alarms(looks(log, agreement.senders)))}


def attack_table(rules, agreement) -> pd.DataFrame:
    rows = []
    for name, note in read_notes(DATA / "attacks" / "capture_metadata.json").items():
        log, times = recording(name), note["injection_interval"]
        start, end = times or (0, log["Time"].iloc[-1])
        kind = next(label for key, label in KINDS.items() if name.startswith(key))
        if times and note["injection_id"] != "XXX":
            fakes = int(mark_attack(log, int(note["injection_id"], 16), note["injection_data_str"], start, end)["Attack"].sum())
        row = {"Recording": name, "Attack": kind, "Way in": "Replaces" if name.endswith("masquerade") else "Adds" if times else "Hidden",
               "Used": "Development" if "_1" in name or name.startswith("max_engine") else "Test", "Seconds": end - start,
               "Fakes": fakes if times and note["injection_id"] != "XXX" else np.nan}
        for check, found in alarms(rules, agreement, log).items():
            hits = found[found["Time"].between(start, end)]
            row[check] = hits["Time"].min() - start if len(hits) else np.inf
            row[f"{check} on target"] = bool(times) and note["injection_id"] != "XXX" and f"{int(note['injection_id'], 16):03X}" in " ".join(
                f"{sender:03X} {why}" for sender, why in zip(hits["Id"], hits["Why"]))
            row[f"{check} before"] = len(separate(found.loc[found["Time"] < start, "Time"]))
        rows.append(row | {"Before": start if times else 0})
    return pd.DataFrame(rows)


def normal_table(rules, agreement) -> pd.DataFrame:
    rows = []
    for name in (*TEST, ROAD):
        log = split_road()[1] if name == ROAD else recording(name)
        row = {"Recording": name, "Minutes": log["Time"].iloc[-1] / 60}
        found = alarms(rules, agreement, log)
        row |= {check: len(separate(found[check]["Time"])) for check in CHECKS}
        row["Any"] = len(separate(pd.concat([f["Time"] for f in found.values()])))
        rows.append(row)
    return pd.DataFrame(rows)


def chart(attacks: pd.DataFrame, path: Path, phone: bool = False) -> None:
    """Which check caught what: how many of the recordings, and the typical wait."""
    injected = attacks[attacks["Way in"] != "Hidden"]
    ways = {"Adds": "Fakes added beside the real messages", "Replaces": "Fakes in place of the real messages"}
    rows = [(way, kind) for way in ways for kind in KINDS.values() if ((injected["Way in"] == way) & (injected["Attack"] == kind)).any()]
    fig, ax = plt.subplots(figsize=(4.5, 7) if phone else (8, 5.8), layout="constrained")
    y, between = 0.0, "\n" if phone else ", "
    for i, (way, kind) in enumerate(rows):
        if i == 0 or rows[i - 1][0] != way:
            y += 0.4
            ax.text(-1.55, y, ways[way], fontsize=11, fontweight="bold", color=INK, va="center")
            y += 0.9
        own = injected[(injected["Way in"] == way) & (injected["Attack"] == kind)]
        ax.text(-1.55, y, "\n".join(kind.rsplit(" ", 1)) if phone else kind, fontsize=10.5, color=INK, va="center")
        for x, check in enumerate(CHECKS):
            caught = own[check][np.isfinite(own[check])]
            full = len(caught) == len(own)
            ax.barh(y, 0.94, 0.86, left=x - 0.47, color=BLUE if full else PART if len(caught) else NONE)
            text = f"{len(caught)} of {len(own)}{between}{caught.median():.2f} s" if len(caught) else "Missed"
            ax.text(x, y, text, ha="center", va="center", fontsize=10, color=WHITE if full else INK)
        y += 1
    for x, check in enumerate(CHECKS):
        ax.text(x, -0.35, check, ha="center", va="center", fontsize=11, fontweight="bold", color=INK)
    ax.set(xlim=(-1.6, len(CHECKS) - 0.5), ylim=(y - 0.4, -0.8))
    ax.axis("off")
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    if not DATA.exists():
        sys.exit(__doc__)
    saved = CACHE / "learned.pkl"
    if "--saved" not in sys.argv:
        pd.to_pickle(learn(), saved)
    rules, agreement = pd.read_pickle(saved)
    print(f"{len(agreement.wanted)} bits predicted, {len(agreement.pairs)} witness pairs trusted, timing level {rules.hurry:.2f}")
    attacks, normal = attack_table(rules, agreement), normal_table(rules, agreement)
    attacks.round(3).to_csv(HERE / "results" / "attacks.csv", index=False)
    normal.round(3).to_csv(HERE / "results" / "normal.csv", index=False)
    chart(attacks, ROOT / "docs" / "assets" / "car-network-attacks.png")
    chart(attacks, ROOT / "docs" / "assets" / "phone" / "car-network-attacks.png", phone=True)
    print(attacks.drop(columns=["Before"]).round(2).to_string(), normal.round(2).to_string(), sep="\n")
