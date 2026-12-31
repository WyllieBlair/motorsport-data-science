"""Test whether the Kalman filters can say which sensor has failed, on races nothing here was tuned on.

The plan, written before any test race was downloaded:

- Every setting in racelab.isolate was chosen on the twelve 2024 rounds in run.py. Its one alarm level is
  set on the same cars, with the same budget as before: one false alarm per ten car races.
- "New circuits" is eight 2025 rounds at circuits that no version of this project has used.
- "New cars" is six 2026 rounds, run to new rules, with cars unlike any it was set on.
- The current method keeps the alarm levels already published in results/levels.csv.
- It cannot name a sensor, so it is given the simplest way to do so: compare each pair of speeds over the
  few seconds after its alarm, and blame the sensor left out of the pair that agrees best.
- Each test is run once, and whatever comes out is reported.

Usage: python which_sensor.py [--faults 3] [--tune]
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab import isolate, sensors
from run import ALLOWED, INK, LIMIT, MUTED, SETTING

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "which-sensor.png"
TESTS = {
    "New circuits": {"year": 2025, "drivers": [1, 4, 16, 63, 14, 10, 6, 23],
                     "circuits": ["Melbourne", "Shanghai", "Jeddah", "Imola", "Montreal", "Interlagos", "Las Vegas",
                                  "Lusail"]},
    # Lando Norris carries number 1 in 2026 and Max Verstappen number 3.
    "New cars": {"year": 2026, "drivers": [3, 1, 16, 63, 14, 10, 30, 23],
                 "circuits": ["Suzuka", "Silverstone", "Monza", "Madring", "Kuala Lumpur", "Lusail"]},
}
MIN_SAMPLES = 9000  # shorter races leave too little to watch
WARM_UP = 120  # seconds of healthy running before each fault
SHARES = (0.01, 0.02, 0.03, 0.05)  # sizes of a steady error
WINDOWS = (5, 10, 20, 40)  # seconds the simple vote could wait after the alarm
VOTE = 20  # right 89% of the time on the 2024 races, against 85% for 10 seconds and 91% for 40


def cars(year: int, circuits: list[str], drivers: list[int]) -> list[isolate.Car]:
    found = []
    for circuit in circuits:
        for driver in drivers:
            try:
                car = isolate.recording(year, circuit, driver)
            except (KeyError, ValueError):  # no data for a car that did not start
                continue
            if len(car.main) >= MIN_SAMPLES and np.isfinite(isolate.learned_by(car)):
                found.append(car)
    return found


def crop(car: isolate.Car, low: float, high: float) -> isolate.Car:
    return isolate.Car(car.name, *(t[t["Time"].between(low, high)].reset_index(drop=True)
                                   for t in (car.main, car.position)))


def usable(main: pd.DataFrame) -> pd.Series:
    """The samples the current method looks at."""
    return (main["Gear"] >= sensors.MIN_GEAR) & (main["Rpm"] >= sensors.MIN_RPM)


class Current:
    """The published method for one car, with a simple vote added to name the sensor."""

    def __init__(self, car: isolate.Car):
        view = car.main[usable(car.main)].reset_index(drop=True)
        self.ratios, self.usual, self.view = sensors.gear_ratios(view), sensors.usual_speed(view), view
        self.watching = float(view["Time"][sensors.monitored(view)].min())
        table = pd.read_csv(HERE / "results" / "levels.csv").set_index(["Method", "Running"])
        self.levels = tuple(table.loc[("Both together", running)].to_dict() for running in ("Usual", "Unusual"))

    def score(self, view: pd.DataFrame) -> pd.Series:
        return sensors.combined(sensors.checks(view, self.ratios), self.levels, sensors.unusual(view, self.usual))

    def alarm(self, healthy: isolate.Car, broken: isolate.Car, start: float) -> float:
        view = broken.main[usable(healthy.main)]
        times = view["Time"][(self.score(view) > 1) & (view["Time"] >= start)]
        return float(times.iloc[0]) if len(times) else np.inf


def vote(run: pd.DataFrame, now: float, window: float) -> str:
    """Blame the sensor left out of the pair of speeds that agree best over the last few seconds."""
    recent = run[run["Time"].between(now - window, now)]
    moved = recent.dropna(subset=["Along"])
    if len(moved) < 3:
        return ""
    time = moved["Time"] - moved["Age"]
    # Average speed between the first and last positions, from positions and from the speed sensor.
    steps = recent["Time"].diff().fillna(0)
    summed = np.interp(time, recent["Time"], (recent["Speed"] * steps).cumsum())
    span = time.iloc[-1] - time.iloc[0]
    if span <= 0:
        return ""
    speed_position = (summed[-1] - summed[0] - moved["Along"].iloc[-1] + moved["Along"].iloc[0]) / span
    speed_engine = (recent["Speed"] - recent["Engine"]).mean()
    if np.isnan(speed_engine):
        return ""
    pairs = {"Position": abs(speed_engine), "Engine speed": abs(speed_position),
             "Speed sensor": abs(speed_position - speed_engine)}
    return min(pairs, key=pairs.get)


def set_level(group: list[isolate.Car]) -> float:
    """The alarm level that keeps to the false alarm budget on healthy cars."""
    runs, scores = watch(group)
    return sensors.alarm_level([(run["Time"].to_numpy(), score) for run, score in zip(runs, scores)],
                               round(ALLOWED * len(group)))


def watch(group: list[isolate.Car], since: list[float] | None = None) -> tuple[list[pd.DataFrame], list[np.ndarray]]:
    """Every healthy car's readings after its learning laps, and the strongest suspicion at each."""
    runs = [isolate.readings(car, isolate.learn(car)) for car in group]
    suspects = isolate.suspicion(isolate.run_filters(runs)[0])
    keeps = [(run["Time"] > (isolate.learned_by(car) if since is None else since[i])).to_numpy()
             for i, (car, run) in enumerate(zip(group, runs))]
    return ([run[keep] for run, keep in zip(runs, keeps)],
            [s[:len(keep)][keep].max(axis=(1, 2)) for s, keep in zip(suspects, keeps)])


def false_alarms(group: list[isolate.Car], level: float) -> pd.DataFrame:
    """Alarms on healthy cars, counting both methods over the same part of each race."""
    old = [Current(car) for car in group]
    since = [max(isolate.learned_by(car), o.watching) for car, o in zip(group, old)]
    runs, scores = watch(group, since)
    rows = []
    for car, o, start, run, score in zip(group, old, since, runs, scores):
        watched = o.view["Time"] > start
        before = sensors.alarms(o.view["Time"][watched].to_numpy(), (o.score(o.view)[watched] > 1).to_numpy())
        now = sensors.alarms(run["Time"].to_numpy(), score > level)
        rows.append({"Car": car.name, "Hours": (run["Time"].iloc[-1] - start) / 3600,
                     "Current": len(before), "Kalman": len(now), "KalmanTimes": " ".join(f"{t:.0f}" for t in now)})
    return pd.DataFrame(rows)


def trials(group: list[isolate.Car], level: float, count: int, seed: int = 0) -> pd.DataFrame:
    """Break every sensor in every way, `count` times in each car, and see what each method says."""
    rng, rows = np.random.default_rng(seed), []
    kinds = [(sensor, fault, 0.05) for sensor, faults in isolate.FAULTS.items() for fault in faults]
    kinds += [(sensor, "Reads low", share) for sensor in ("Speed sensor", "Engine speed") for share in SHARES[:-1]]
    for car in group:
        known, old = isolate.learn(car), Current(car)
        time = car.main["Time"][usable(car.main)]
        begin = max(isolate.learned_by(car), old.watching) + WARM_UP
        time = time[(time > begin) & (time < car.main["Time"].iloc[-1] - LIMIT)]
        cases, runs = [], []
        for sensor, fault, share in kinds:
            for start in rng.choice(time, count, replace=False) + 0.01:
                healthy = crop(car, start - WARM_UP, start + LIMIT)
                broken = isolate.add_fault(healthy, sensor, fault, start, rng, share)
                run = isolate.readings(broken, known)
                alarm = old.alarm(healthy, broken, start) if sensor != "Position" else np.inf
                votes = {f"Vote{w}": vote(run, alarm + w, w) if np.isfinite(alarm) else "" for w in WINDOWS}
                truth = healthy.main["Speed"].to_numpy() / isolate.KMH
                cases.append((sensor, fault, share, start, alarm - start, votes, truth))
                runs.append(run)
        evidence, speeds = isolate.run_filters(runs)
        for (sensor, fault, share, start, alarm, votes, truth), run, suspects, speed in zip(
                cases, runs, isolate.suspicion(evidence), speeds):
            verdict = isolate.judge(run, suspects, speed, start, level, truth)
            after = run["Time"] >= start + min(verdict.named, LIMIT)
            rows.append({"Car": car.name, "Sensor": sensor, "Fault": fault, "Share": share, "CurrentAlarm": alarm,
                         **votes, "Alarm": verdict.alarm, "NamedAt": verdict.named, "Named": verdict.sensor,
                         "Way": verdict.way, "FilterError": verdict.error,
                         "ReadingError": (run["Speed"] - truth)[after].abs().median() * isolate.KMH})
    return pd.DataFrame(rows)


def shared_trials(group: list[isolate.Car], level: float, count: int) -> pd.DataFrame:
    """The same, with the cars split between processors. Each car has its own fixed random numbers."""
    with ProcessPoolExecutor() as pool:
        parts = [pool.submit(trials, [car], level, count, seed) for seed, car in enumerate(group)]
        return pd.concat([part.result() for part in parts], ignore_index=True)


def summary(table: pd.DataFrame) -> pd.DataFrame:
    """One row per kind of fault."""
    named = table["Named"] != ""
    voted = table[f"Vote{VOTE}"] != ""
    table = table.assign(
        AlarmIn60=table["Alarm"] <= 60, CurrentIn60=table["CurrentAlarm"] <= 60,
        Right=(table["Named"] == table["Sensor"]).where(named).astype(float),
        VoteRight=(table[f"Vote{VOTE}"] == table["Sensor"]).where(voted).astype(float),
        RightIn60=(table["Named"] == table["Sensor"]) & (table["NamedAt"] <= 60),
        VoteRightIn60=(table[f"Vote{VOTE}"] == table["Sensor"]) & (table["CurrentAlarm"] + VOTE <= 60))
    return table.groupby(["Sensor", "Fault", "Share"], sort=False).agg(
        Faults=("Alarm", "size"), CurrentSeconds=("CurrentAlarm", "median"), CurrentIn60=("CurrentIn60", "mean"),
        VoteRight=("VoteRight", "mean"), VoteRightIn60=("VoteRightIn60", "mean"),
        Seconds=("Alarm", "median"), In60=("AlarmIn60", "mean"), NamedSeconds=("NamedAt", "median"),
        NamedEver=("Right", "count"), Right=("Right", "mean"), RightIn60=("RightIn60", "mean"),
        ReadingError=("ReadingError", "median"), FilterError=("FilterError", "median")).reset_index()


def plot(table: pd.DataFrame, path: Path) -> None:
    """Share of faults put down to the right sensor within a minute, for one test."""
    names = {"Reads low": "Reads 5% low", "Spikes": "Random spikes", "Dropout": "Drops to zero", "Stuck": "Stuck",
             "Slow drift": "Slow drift"}
    fig, axes = plt.subplots(3, 1, figsize=(8, 8.2), layout="constrained", sharex=True,
                             height_ratios=[len(isolate.FAULTS[s]) for s in isolate.SENSORS])
    for ax, sensor in zip(axes, isolate.SENSORS):
        rows = table[(table["Sensor"] == sensor) & (table["Share"] == 0.05)]
        at = np.arange(len(rows))
        for offset, column, colour, label in ((-0.2, "VoteRightIn60", "#ed2024", "Earlier check, then a simple vote"),
                                              (0.2, "RightIn60", "#404040", "Kalman filters")):
            if sensor == "Position" and column == "VoteRightIn60":
                continue  # the earlier check never looks at position
            ax.barh(at + offset, rows[column], 0.36, color=colour, label=label)
            for y, share in zip(at + offset, rows[column]):
                ax.text(share + 0.01, y, f"{share:.0%}", va="center", fontsize=9, color=INK)
        ax.set_yticks(at, [names[fault] for fault in rows["Fault"]], color=INK)
        ax.invert_yaxis()
        ax.set_title(f"{sensor} fails", loc="left", fontsize=11, color=INK)
        ax.set_xlim(0, 1.08)
        ax.xaxis.set_major_formatter(lambda x, _: f"{x:.0%}")
        ax.grid(axis="x", color="#e5e2ee", lw=0.8)
        ax.set_axisbelow(True)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, colors=INK)
    axes[-1].set_xlabel("Faults put down to the right sensor within a minute", color=MUTED)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper center", ncols=2, frameon=False,
               labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--faults", type=int, default=3, help="faults of each kind per car")
    parser.add_argument("--tune", action="store_true", help="look only at the 2024 races, and leave the tests alone")
    args = parser.parse_args()

    known = cars(**SETTING)
    level = set_level(known)
    print(f"Alarm level {level:.1f}, from {len(known)} cars")
    groups = {"Setting": known} if args.tune else {name: cars(**test) for name, test in TESTS.items()}
    tables, wrong = [], []
    for name, group in groups.items():
        alarms = false_alarms(group, level)
        wrong.append(alarms.assign(Test=name))
        print(f"\n{name}: {len(group)} cars, {alarms['Hours'].sum():.0f} hours. False alarms: "
              f"{alarms['Current'].sum()} current method, {alarms['Kalman'].sum()} Kalman filters")
        tables.append(shared_trials(group, level, args.faults).assign(Test=name))
        print(summary(tables[-1]).round(2).to_string(index=False))
        if args.tune:
            for window in WINDOWS:
                voted = tables[-1][tables[-1][f"Vote{window}"] != ""]
                print(window, round((voted[f"Vote{window}"] == voted["Sensor"]).mean(), 3), len(voted))
    if args.tune:
        return

    results = HERE / "results"
    kinds = pd.concat([summary(table).assign(Test=name) for name, table in zip(groups, tables)])
    everything = pd.concat(tables)
    named = everything[everything["Named"] != ""]
    mixed = named.groupby(["Test", "Sensor", "Named"]).size().unstack(fill_value=0).reset_index()
    for name, frame in {"which-sensor": kinds, "which-sensor-named": mixed,
                        "which-sensor-false-alarms": pd.concat(wrong)}.items():
        frame.round(3).to_csv(results / f"{name}.csv", index=False)
    (results / "which-sensor-level.csv").write_text(f"Level,Cars\n{level:.3f},{len(known)}\n")
    print(mixed.to_string(index=False))
    plot(kinds[kinds["Test"] == "New circuits"], SITE_FIGURE)


if __name__ == "__main__":
    main()
