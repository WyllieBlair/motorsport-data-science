"""Work out the shape of 11 Australian circuits and save each to tracks/.

Six come from the author's own iRacing laps (Garage 61, kept out of the
repository), five from drawings in OpenStreetMap, saved in tracks/osm.json.

Usage: python add_circuits.py
"""

import json
import random
from pathlib import Path

import numpy as np

from racelab import circuits, driving, garage61

TRACKS = Path(__file__).parent / "tracks"
CHOSEN = garage61.CACHE / "circuits.json"  # details of the laps used
DRIVEN = {"Bathurst": 79, "Adelaide": 498, "Phillip Island": 125, "Sandown": 375, "Winton": 357, "The Bend": 457}
SKIPPED = "GR86"  # its laps are far slower
CLOSE = 1.04  # laps this far off a car's best are still driven properly


def choose() -> dict[str, list[dict]]:
    """Some of the author's laps in several cars, because more variety shows more of the track."""
    if CHOSEN.exists():
        return json.loads(CHOSEN.read_text())
    random.seed(1)
    chosen = {}
    for name, number in DRIVEN.items():
        found = json.loads(garage61.request("laps", tracks=number, drivers="me", group="none", lapTypes=1,
                                            unclean="true"))["items"]
        cars = {}
        for lap in sorted(found, key=lambda lap: lap["lapTime"]):
            if lap["canViewTelemetry"] and not any(lap.get(flag) for flag in garage61.PARTIAL):
                cars.setdefault(lap["car"]["name"], []).append(lap)
        chosen[name] = []
        for car, laps in cars.items():
            if SKIPPED in car:
                continue
            laps = [lap for lap in laps if lap["lapTime"] < CLOSE * laps[0]["lapTime"]]
            count = 8 if "Supercars" in car else 12 if len(cars) < 5 else 7
            picked = laps[:3] + random.sample(laps[3:], min(count - 3, len(laps[3:])))
            chosen[name] += [{"id": lap["id"], "car": car, "lapTime": lap["lapTime"], "airDensity": lap["airDensity"]}
                             for lap in picked]
    CHOSEN.parent.mkdir(parents=True, exist_ok=True)
    CHOSEN.write_text(json.dumps(chosen))
    return chosen


def read(name: str) -> list[tuple[dict, object]]:
    """Every usable lap at one circuit, with its details."""
    laps = [(lap, driving.read(garage61.download(lap["id"]))) for lap in choose()[name]]
    return [(lap, table) for lap, table in laps if table is not None]


def main() -> None:
    shapes = {name: circuits.from_laps([table for _, table in read(name)]) for name in DRIVEN}
    # OpenStreetMap has no widths, so the usual width of the six measured circuits is assumed.
    usual = round(float(np.median([np.median(shape[:, 2:].sum(axis=1)) for shape in shapes.values()])))
    drawn = json.loads((TRACKS / "osm.json").read_text())["circuits"]
    shapes |= {name: circuits.from_ways(ways, usual) for name, ways in drawn.items()}
    for name, shape in shapes.items():
        path = TRACKS / f"{name.lower().replace(' ', '-')}.csv"
        np.savetxt(path, shape, fmt="%.2f", delimiter=",", header="x_m,y_m,w_tr_right_m,w_tr_left_m")
        length = np.linalg.norm(np.roll(shape[:, :2], -1, axis=0) - shape[:, :2], axis=1).sum()
        width = shape[:, 2:].sum(axis=1)
        print(f"{name}: {length:.0f} m, {width.min():.1f} to {width.max():.1f} m wide, usually {np.median(width):.1f}")


if __name__ == "__main__":
    main()
