"""Draws real against modelled speed on a lap the model never saw, wide and for phones."""

import json
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from racelab import charts  # noqa: E402

HERE = Path(__file__).parent
ASSETS = HERE.parents[1] / "docs" / "assets"
SESSION, DRIVER = "2024 sprint qualifying", "PIA"


def main() -> None:
    lap = next(r for r in json.loads((HERE / "results" / "laps.json").read_text()) if (r["session"], r["driver"]) == (SESSION, DRIVER))
    circuit = json.loads((HERE.parents[1] / "docs" / "race-engineer" / "circuit.json").read_text())
    run = json.loads(subprocess.run(["node", str(HERE / "lap.mjs"), str(lap["air"])], capture_output=True, text=True, check=True).stdout)
    far = [i * circuit["step"] / 1000 for i in range(len(run))]
    for folder, size in ((ASSETS, (10, 4.2)), (ASSETS / "phone", (4, 3.6))):
        fig, ax = plt.subplots(figsize=size)
        ax.plot(far, [3.6 * v for v in lap["speed"]], color=charts.INK, lw=1.6, label="Oscar Piastri, 2024")
        ax.plot(far, run, color=charts.BLUE, lw=2, label="Model")
        ax.set(xlabel="Distance round the lap (km)", ylabel="Speed (km/h)", ylim=(0, 350), xlim=(0, far[-1]))
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.legend(frameon=False, loc="lower right", ncols=2 if folder == ASSETS else 1, fontsize=None if folder == ASSETS else 8)
        fig.tight_layout()
        fig.savefig(folder / "race-engineer-lap.png", dpi=180 if folder == ASSETS else 200)


if __name__ == "__main__":
    main()
