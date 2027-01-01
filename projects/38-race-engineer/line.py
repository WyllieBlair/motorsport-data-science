"""Is the racing line the quickest one for this car?

The line on the page was worked out for the car in "What makes a lap fast". This searches again from there with the race engineer's own two-axle car,
first keeping the whole car inside the white lines, then letting half of it over them. The page does not use the answer. Takes about a minute.
Run: PYTHONPATH=src python projects/38-race-engineer/line.py
"""

import json
import subprocess
from pathlib import Path

import numpy as np

from racelab.lines import HALF_CAR, STEER, Track, improve

HERE = Path(__file__).parent


def main() -> None:
    circuit = json.loads((HERE / "../../docs/race-engineer/circuit.json").read_text())
    middle, low, high, line = (np.array(circuit[k], dtype=float) for k in ("middle", "low", "high", "line"))
    ahead = np.roll(middle, -1, axis=0) - np.roll(middle, 1, axis=0)
    ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
    left = np.column_stack([-ahead[:, 1], ahead[:, 0]])
    report = {}
    with subprocess.Popen(["node", str(HERE / "line.mjs")], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as node:
        def laps(offsets: np.ndarray) -> np.ndarray:
            count = offsets.shape[1]
            node.stdin.write(np.int32(count).tobytes() + np.ascontiguousarray(offsets.T).tobytes())
            node.stdin.flush()
            return np.frombuffer(node.stdout.read(8 * count))

        report["page"] = {"lap": round(float(laps(line[:, None])[0]), 3)}
        for name, inside in (("inside_the_lines", HALF_CAR), ("half_over_the_lines", 0.0)):
            track = Track("Interlagos", middle, left, low + inside, high - inside)
            best, _ = improve(track, np.clip(line, track.low + 1e-6, track.high - 1e-6), laps, STEER, 60)
            report[name] = {"lap": round(float(laps(best[:, None])[0]), 3), "moved_m": round(float(np.abs(best - line).mean()), 2)}
        node.stdin.close()
    (HERE / "results" / "line.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
