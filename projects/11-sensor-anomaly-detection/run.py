"""Set alarm levels on one season, then break the speed sensor in the next and time the alarms.

Usage: python run.py [--faults 5]
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.charts import BLUE, DARK, GREY, GRID, INK, MUTED, PAPER
from racelab.sensors import (FAULTS, METHODS, NEEDED, alarms, calibrate, calibrate_apart, checks, combined, delays,
                             gear_ratios, monitored, telemetry, unusual, usual_speed)

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "sensor-anomaly.png"
COLOURS = {"Simple limits": GREY, "Engine check": DARK, "Both together": BLUE}
# One car from each of eight teams. The 2025 races were not looked at until every choice was final.
SETTING = {"year": 2024, "drivers": [1, 4, 16, 63, 14, 10, 22, 23],
           "circuits": ["Catalunya", "Suzuka", "Sakhir", "Monza", "Hungaroring", "Austin", "Spielberg",
                        "Silverstone", "Baku", "Mexico City", "Yas Marina Circuit", "Zandvoort"]}
TESTING = {"year": 2025, "drivers": [1, 4, 16, 63, 14, 10, 6, 23],
           "circuits": ["Sakhir", "Suzuka", "Miami", "Spielberg", "Monza", "Singapore"]}
FIRST_ROUNDS = 8  # of the setting races, used by the earlier version
CHOSEN = "Separate levels"
MIN_SAMPLES = 6000  # shorter races leave too little to monitor
ALLOWED = 0.1  # false alarms per car per race
LIMIT = 120  # seconds a method has to raise the alarm


def cars(year: int, circuits: list[str], drivers: list[int]) -> list[pd.DataFrame]:
    found = []
    for circuit in circuits:
        for driver in drivers:
            try:
                car = telemetry(year, circuit, driver)
            except (KeyError, ValueError):  # no data for a car that did not start
                continue
            if len(car) >= MIN_SAMPLES:
                found.append(car)
    return found


def watched(car: pd.DataFrame, needed: int = NEEDED) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    keep = monitored(car)
    return car[keep], checks(car, gear_ratios(car, needed))[keep], unusual(car, usual_speed(car))[keep]


def set_levels(known: list[tuple], apart: bool = False) -> dict:
    allowed, healthy = round(ALLOWED * len(known)), [(car, signs) for car, signs, _ in known]
    return calibrate_apart(healthy, [odd for *_, odd in known], allowed) if apart else calibrate(healthy, allowed)


def count_alarms(healthy: list, level) -> int:
    return sum(len(alarms(car["Time"].to_numpy(), (combined(signs, level, odd) > 1).to_numpy()))
               for car, signs, odd in healthy)


def plot(table: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 5.4), layout="constrained")
    height = 0.26
    for i, method in enumerate(METHODS):
        rows = table[table["Method"] == method].set_index("Fault").loc[list(FAULTS)]
        at = np.arange(len(FAULTS)) + (i - 1) * height
        ax.barh(at, rows["Within60"], height * 0.9, color=COLOURS[method], label=method)
        for y, share in zip(at, rows["Within60"]):
            ax.text(share + 0.01, y, f"{share:.0%}", va="center", fontsize=9, color=INK)
    ax.set_yticks(range(len(FAULTS)), FAULTS, color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.08)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:.0%}")
    ax.set_xlabel("Faults caught within a minute", color=MUTED)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1), ncols=3, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--faults", type=int, default=5, help="faults of each kind per car")
    args = parser.parse_args()

    known, testing = cars(**SETTING), cars(**TESTING)
    early = len(cars(**{**SETTING, "circuits": SETTING["circuits"][:FIRST_ROUNDS]}))
    setting, healthy = [watched(car) for car in known], [watched(car) for car in testing]
    hours = sum(np.minimum(car["Time"].diff(), 5).sum() for car, *_ in healthy) / 3600
    print(f"{len(setting)} cars to set levels, {len(testing)} to test, {hours:.0f} hours watched")

    versions = {"Eight rounds": set_levels(setting[:early]), "One set of levels": set_levels(setting),
                CHOSEN: set_levels(setting, apart=True)}
    wrong = [{"Version": version, "Method": method, "FalseAlarms": count_alarms(healthy, level),
              "PerCarRace": count_alarms(healthy, level) / len(testing)}
             for version, levels in versions.items() for method, level in levels.items()]
    # The first version trusted every gear, however few samples it had.
    first = set_levels([watched(car, needed=1) for car in known[:early]])
    before = [watched(car, needed=1) for car in testing]
    wrong += [{"Version": "Every gear trusted", "Method": method, "FalseAlarms": count_alarms(before, level),
               "PerCarRace": count_alarms(before, level) / len(testing)} for method, level in first.items()]

    rows, rng = [], np.random.default_rng(0)
    every = {(version, method): level for version, levels in versions.items() for method, level in levels.items()}
    for fault in FAULTS:
        found = []
        for car in testing:
            times = car["Time"][monitored(car)]
            times = times[times < times.max() - LIMIT]
            for start in rng.choice(times, args.faults, replace=False):
                found.append(delays(car, fault, start + 0.01, every, rng, LIMIT))
        for (version, method), waits in pd.DataFrame(found).items():
            rows.append({"Version": version, "Fault": fault, "Method": method, "Faults": len(waits),
                         "Within10": (waits <= 10).mean(), "Within60": (waits <= 60).mean(),
                         "Within120": (waits <= LIMIT).mean(), "MedianSeconds": waits.median()})

    levels = [{"Method": method, "Running": running, **level} for method, pair in versions[CHOSEN].items()
              for running, level in zip(("Usual", "Unusual"), pair)]
    results = HERE / "results"
    results.mkdir(exist_ok=True)
    caught = pd.DataFrame(rows)
    for name, frame in {"detection": caught, "false-alarms": pd.DataFrame(wrong),
                        "levels": pd.DataFrame(levels)}.items():
        frame.round(3).to_csv(results / f"{name}.csv", index=False)
        print(frame.round(2).to_string(index=False), end="\n\n")
    plot(caught[caught["Version"] == CHOSEN], SITE_FIGURE)


if __name__ == "__main__":
    main()
