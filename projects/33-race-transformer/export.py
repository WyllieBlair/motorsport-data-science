"""Write the trained model as one small file for the browser, with a made-up race to check the browser's sums against.

    python export.py --name final
"""

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from evaluate import KEEP
from racelab import unfold, unfold_model as um
from racelab.unfold import PIT, Race

HERE = Path(__file__).parent
SITE = HERE.parents[1] / "docs" / "race-futures"


def practice_race() -> Race:
    """An invented race, so that the check needs no real timing data."""
    dice = np.random.default_rng(5)
    laps, cars = 16, 8
    seconds = 88 + np.arange(cars) * 0.15 + dice.normal(0, 0.3, (laps, cars))
    seconds[0] += 6 + np.arange(cars) * 0.4
    event = np.zeros((laps, cars), int)
    for car, lap in enumerate([6, 7, 5, 8, 9, 6, 10, 7]):
        event[lap, car] = PIT
        seconds[lap, car] += 3
        seconds[lap + 1, car] += 19
    event[11, 5], event[12:, 5], seconds[11:, 5] = 2, -1, np.nan
    quali = np.arange(cars) * 0.002
    quali[6] = np.nan
    return Race(0, 2024, "Practice", "monza", [f"car {i}" for i in range(cars)], ["team"] * cars, 82.0, quali,
                np.linspace(0.9, 0.2, cars), np.linspace(0.8, 0.3, cars), seconds, event)


def chances(model, circuits, race) -> float:
    """How likely the model finds this race, as a log."""
    batch = um.collate([unfold.sequence(race, model.shape.last_year)], [um.circuit_id(circuits, race.circuit)])
    with torch.no_grad():
        parts = um.losses(model, batch)
    return -float(sum(p.sum() for p in parts))


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--name", default="final")
    ask.add_argument("--to", type=Path, default=SITE)
    a = ask.parse_args()
    model, kept = um.load(HERE / "data" / f"{a.name}.pt")
    names, parts = [], []
    for name, value in model.state_dict().items():
        value = value.half()
        model.state_dict()[name].copy_(value.float())
        names.append([name, list(value.shape)])
        parts.append(value.numpy().astype("<f2").tobytes())
    shape = kept["shape"]
    head = json.dumps({"width": shape["width"], "heads": shape["heads"], "blocks": shape["blocks"], "write_blocks": shape["write_blocks"],
                       "most_laps": um.MOST_LAPS, "keep": KEEP, "last_year": model.shape.last_year, "circuits": kept["circuits"],
                       "inputs": unfold.INPUTS, "edges": unfold.EDGES.round(9).tolist(), "tensors": names}).encode()
    head += b" " * (-len(head) % 4)
    a.to.mkdir(parents=True, exist_ok=True)
    (a.to / "model.bin").write_bytes(len(head).to_bytes(4, "little") + head + b"".join(parts))
    race = practice_race()
    clean = lambda table: [[None if np.isnan(x) else round(float(x), 4) for x in row] for row in table]
    race.seconds = race.seconds.round(4)
    (a.to / "check.json").write_text(json.dumps({
        "race": {"year": race.year, "laps": race.laps, "circuit": race.circuit, "pole": race.pole, "seconds": clean(race.seconds),
                 "event": race.event.tolist(), "cars": [{"quali": q[0], "driverForm": d, "teamForm": t} for q, d, t in
                                                         zip(clean(race.quali[:, None]), race.driver_form.tolist(), race.team_form.tolist())]},
        "likely": chances(model, kept["circuits"], race)}) + "\n")
    print(f"{(a.to / 'model.bin').stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
