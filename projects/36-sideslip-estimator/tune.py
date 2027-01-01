"""Choose how far each filter trusts its model and its sensors, without touching the test laps.

The car is fitted to the learning laps. The settings are then the ones that do best on those and the checking
laps together. Writes results/tuning.json, which run.py reads. Takes about a minute on four cores.
"""

import json
from dataclasses import asdict, replace
from itertools import product
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import sessions
from racelab import sideslip

SLOPES, GRIPS, SIDES = [0.1, 0.2, 0.4, 0.8], [0.005, 0.01, 0.02], [2.0, 3.5, 5.0, 7.0, 12.0]
FADES = [0.5, 1, 2, 3, 4, 6, 8]  # seconds
LAPS = sessions.load(sessions.LEARN | sessions.CHECK)
SHORT = [lap for laps in LAPS.values() for lap in laps[:2]]


def error(job) -> float:
    """Average error of one filter over the short list of laps, in degrees."""
    runs = sideslip.run(SHORT, *job)
    return float(np.mean([sideslip.score([lap], [r["Sideslip"].to_numpy()])["RMS"] for lap, r in zip(SHORT, runs)]))


if __name__ == "__main__":
    dry = [lap for name in sessions.LEARN if not sessions.LEARN[name][2] for lap in LAPS[name]]
    out = {}
    with Pool() as pool:
        for name, shape, grips in (("Extended filter", lambda car: car, GRIPS), ("Linear filter", sideslip.linear, [1e-6])):
            car = sideslip.fit(dry, shape)
            tried = [replace(sideslip.Tuning(), slope=s, grip=g, side_sensor=f) for s, g, f in product(SLOPES, grips, SIDES)]
            errors = pool.map(error, [(car, tuning) for tuning in tried], chunksize=1)
            order = sorted(range(len(tried)), key=errors.__getitem__)
            for i in order[:5]:
                print(name, round(errors[i], 3), tried[i])
            out[name] = asdict(tried[order[0]])
    fades = [np.mean([sideslip.score([lap], [sideslip.adding_up(lap, fade)])["RMS"] for lap in SHORT]) for fade in FADES]
    print({fade: round(float(error), 3) for fade, error in zip(FADES, fades)})
    out["Adding up"] = FADES[int(np.argmin(fades))]
    (Path(__file__).parent / "results" / "tuning.json").write_text(json.dumps(out, indent=2) + "\n")
