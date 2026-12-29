"""Set alarm levels on some races, then break the speed sensor in others and time the alarms.

Usage: python run.py [--faults 5]
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.sensors import (FAULTS, METHODS, NEEDED, alarms, calibrate, checks, combined, delays, gear_ratios,
                             monitored, telemetry)

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "sensor-anomaly.png"
INK, MUTED = "#001F27", "#5a636d"
COLOURS = {"Simple limits": "#F2A61A", "Engine check": "#7FB0BA", "Both together": "#025F73"}
YEAR = 2024
SETTING = ["Catalunya", "Suzuka", "Sakhir", "Monza", "Hungaroring", "Austin", "Spielberg", "Silverstone"]
TESTING = ["Baku", "Mexico City", "Yas Marina Circuit", "Zandvoort"]
DRIVERS = [1, 4, 16, 63, 14, 10, 22, 23]  # one car from each of eight teams
MIN_SAMPLES = 6000  # shorter races leave too little to monitor
ALLOWED = [0.1, 0.5]  # false alarms per car per race
LIMIT = 120  # seconds a method has to raise the alarm


def cars(circuits: list[str]) -> list[pd.DataFrame]:
    found = []
    for circuit in circuits:
        for driver in DRIVERS:
            try:
                car = telemetry(YEAR, circuit, driver)
            except (KeyError, ValueError):  # no data for a car that did not start
                continue
            if len(car) >= MIN_SAMPLES:
                found.append(car)
    return found


def watched(car: pd.DataFrame, needed: int = NEEDED) -> tuple[pd.DataFrame, pd.DataFrame]:
    keep = monitored(car)
    return car[keep], checks(car, gear_ratios(car, needed))[keep]


def count_alarms(healthy: list, level: dict[str, float]) -> int:
    return sum(len(alarms(car["Time"].to_numpy(), (combined(signs, level) > 1).to_numpy()))
               for car, signs in healthy)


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
    ax.grid(axis="x", color="#e3e7ea", lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1), ncols=3, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--faults", type=int, default=5, help="faults of each kind per car")
    args = parser.parse_args()

    known, testing = cars(SETTING), cars(TESTING)
    setting = [watched(car) for car in known]
    healthy = [watched(car) for car in testing]
    hours = sum(np.minimum(car["Time"].diff(), 5).sum() for car, _ in healthy) / 3600
    print(f"{len(setting)} cars to set levels, {len(testing)} to test, {hours:.0f} hours watched")

    rows, wrong = [], []
    for allowed in ALLOWED:
        levels = calibrate(setting, round(allowed * len(setting)))
        for method, level in levels.items():
            count = count_alarms(healthy, level)
            wrong.append({"Allowed": allowed, "Method": method, "FalseAlarms": count,
                          "PerCarRace": count / len(testing), **level})
        rng = np.random.default_rng(0)  # the same faults for every setting
        for fault in FAULTS:
            found = []
            for car in testing:
                times = car["Time"][monitored(car)]
                times = times[times < times.max() - LIMIT]
                for start in rng.choice(times, args.faults, replace=False):
                    found.append(delays(car, fault, start + 0.01, levels, rng, LIMIT))
            for method, waits in pd.DataFrame(found).items():
                rows.append({"Allowed": allowed, "Fault": fault, "Method": method, "Faults": len(waits),
                             "Within10": (waits <= 10).mean(),
                             "Within60": (waits <= 60).mean(), "Within120": (waits <= LIMIT).mean(),
                             "MedianSeconds": waits.median()})

    # The first version trusted every gear, however few samples it had.
    first = calibrate([watched(car, needed=1) for car in known], round(ALLOWED[0] * len(known)))
    before = [watched(car, needed=1) for car in testing]
    for method, level in first.items():
        count = count_alarms(before, level)
        wrong.append({"Allowed": ALLOWED[0], "Method": f"{method}, first version", "FalseAlarms": count,
                      "PerCarRace": count / len(testing), **level})

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    caught = pd.DataFrame(rows)
    for name, frame in {"detection": caught, "false-alarms": pd.DataFrame(wrong)}.items():
        frame.round(3).to_csv(results / f"{name}.csv", index=False)
        print(frame.round(2).to_string(index=False), end="\n\n")
    plot(caught[caught["Allowed"] == ALLOWED[0]], SITE_FIGURE)


if __name__ == "__main__":
    main()
