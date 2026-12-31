"""Test whether the Kalman filters can say which sensor has failed, on races nothing here was tuned on.

There were two tests, each planned and committed before its races were looked at.

The first used eight 2025 rounds and six from 2026. The filters named the right sensor, but raised far too
many false alarms. The fixes were then made with those races open, so those races stopped being a test.

The second test, planned here:

- Every setting in racelab.isolate was chosen on the twelve 2024 rounds in run.py and the races of the first
  test. The one alarm level is set on the 2024 and 2025 races among them, with the same budget as before: one
  false alarm per ten car races.
- "2025 races" is every 2025 round this project has never used.
- "2026 races" is six rounds it has never used. The cars and rules are new, and in the first test the 2026
  data feed often froze, so more false alarms are expected.
- The earlier check gets the same chance: its alarm levels are set again on the same races and budget.
- It cannot name a sensor, so it is given the simplest way to do so: compare each pair of speeds over a few
  seconds after its alarm, and blame the sensor left out of the pair that agrees best.
- The test is run once, and whatever comes out is reported.

Added after seeing the result of the second test, with no setting changed. The filters raised more false
alarms than the earlier check, so the two were not compared on equal terms. Two more versions are reported:

- "Same false alarms": the filters' level is raised until they give as many as the earlier check did.
- "Naming only": the earlier check raises the alarm, and the filters only name the sensor.

Usage: python which_sensor.py [--faults 3] [--tune]
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.charts import BLUE, GREY, GRID, INK, MUTED, PAPER
from racelab import isolate, sensors
from run import ALLOWED, LIMIT, SETTING

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "which-sensor.png"
DRIVERS = {2025: [1, 4, 16, 63, 14, 10, 6, 23],
           2026: [3, 1, 16, 63, 14, 10, 30, 23]}  # Lando Norris carries number 1 in 2026 and Max Verstappen 3
FIRST_TEST = {
    2025: ["Melbourne", "Shanghai", "Jeddah", "Imola", "Montreal", "Interlagos", "Las Vegas", "Lusail"],
    2026: ["Suzuka", "Silverstone", "Monza", "Madring", "Kuala Lumpur", "Lusail"]}
SECOND_TEST = {
    2025: ["Monte Carlo", "Catalunya", "Silverstone", "Spa-Francorchamps", "Hungaroring", "Zandvoort", "Baku", "Austin",
           "Mexico City", "Yas Marina Circuit"],
    2026: ["Melbourne", "Shanghai", "Spa-Francorchamps", "Montreal", "Spielberg", "Austin"]}
MIN_SAMPLES = 9000  # shorter races leave too little to watch
WARM_UP = 120  # seconds of healthy running before each fault
SHARES = (0.01, 0.02, 0.03, 0.05)  # sizes of a steady error
WINDOWS = (5, 10, 20, 40)  # seconds the simple vote could wait after the alarm
VOTE = 20  # right 89% of the time on the setting races, against 86% for 10 seconds and no better at 40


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
    """The samples the earlier check looks at."""
    return (main["Gear"] >= sensors.MIN_GEAR) & (main["Rpm"] >= sensors.MIN_RPM)


class Current:
    """The earlier check for one car, with a simple vote added to name the sensor."""

    def __init__(self, car: isolate.Car, levels: tuple[dict, dict] | None = None):
        self.view = car.main[usable(car.main)].reset_index(drop=True)
        self.ratios, self.usual = sensors.gear_ratios(self.view), sensors.usual_speed(self.view)
        self.watched = sensors.monitored(self.view)
        self.watching = float(self.view["Time"][self.watched].min())
        self.levels = levels

    def signs(self) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
        """What setting its alarm levels needs."""
        keep = self.watched
        return (self.view[keep], sensors.checks(self.view, self.ratios)[keep],
                sensors.unusual(self.view, self.usual)[keep])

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


@dataclass
class Watched:
    """One healthy car after its opening laps, and what those laps taught."""

    run: pd.DataFrame
    score: np.ndarray  # the strongest suspicion at each sample
    known: isolate.Known
    allowed: np.ndarray


def watch(group: list[isolate.Car]) -> list[Watched]:
    known = [isolate.learn(car) for car in group]
    runs = [isolate.readings(car, k) for car, k in zip(group, known)]
    evidence = isolate.run_filters(runs)[0]
    learning = [(run["Time"] <= isolate.learned_by(car)).to_numpy() for car, run in zip(group, runs)]
    allowed = np.array([isolate.usual_evidence(e[:len(l)], l) for e, l in zip(evidence, learning)])
    suspects = isolate.suspicion(evidence, allowed, np.array([l.sum() for l in learning]))
    return [Watched(run[~l], s[:len(l)][~l].max(axis=(1, 2)), k, a)
            for run, l, s, k, a in zip(runs, learning, suspects, known, allowed)]


def set_level(watched: list[Watched]) -> float:
    """The alarm level that keeps to the false alarm budget on healthy cars."""
    return sensors.alarm_level([(w.run["Time"].to_numpy(), w.score) for w in watched], round(ALLOWED * len(watched)))


def earlier_levels(group: list[isolate.Car]) -> tuple[dict, dict]:
    """Alarm levels for the earlier check, set in its own way on the same cars."""
    signs = [Current(car).signs() for car in group]
    return sensors.calibrate_apart([(view, sign) for view, sign, _ in signs], [odd for *_, odd in signs],
                                   round(ALLOWED * len(group)))["Both together"]


def false_alarms(group: list[isolate.Car], watched: list[Watched], level: float, earlier: tuple[dict, dict]) -> pd.DataFrame:
    """Alarms on healthy cars, counting both methods over the same part of each race."""
    rows = []
    for car, w in zip(group, watched):
        old = Current(car, earlier)
        start = max(isolate.learned_by(car), old.watching)
        shared, times = old.view["Time"] > start, w.run["Time"].to_numpy()
        before = sensors.alarms(old.view["Time"][shared].to_numpy(), (old.score(old.view)[shared] > 1).to_numpy())
        now = sensors.alarms(times, (w.score > level) & (times > start))
        rows.append({"Car": car.name, "Hours": (times[-1] - start) / 3600,
                     "Current": len(before), "Kalman": len(now), "KalmanTimes": " ".join(f"{t:.0f}" for t in now)})
    return pd.DataFrame(rows)


def trials(car: isolate.Car, watched: Watched, levels: dict[str, float], earlier: tuple[dict, dict], count: int, seed: int) -> pd.DataFrame:
    """Break every sensor of one car in every way, `count` times each, and see what each method says."""
    rng, rows = np.random.default_rng(seed), []
    kinds = [(sensor, fault, 0.05) for sensor, faults in isolate.FAULTS.items() for fault in faults]
    kinds += [(sensor, "Reads low", share) for sensor in ("Speed sensor", "Engine speed") for share in SHARES[:-1]]
    known, old = watched.known, Current(car, earlier)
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
    suspects_of_all = isolate.suspicion(evidence, np.tile(watched.allowed, (len(runs), 1)))
    for (sensor, fault, share, start, alarm, votes, truth), run, suspects, speed in zip(
            cases, runs, suspects_of_all, speeds):
        for version, level in {**levels, "Naming only": np.nan}.items():
            verdict = isolate.judge(run, suspects, speed, start, level, truth,
                                    start + alarm if version == "Naming only" else None)
            after = run["Time"] >= start + min(verdict.named, LIMIT)
            rows.append({"Version": version, "Car": car.name, "Sensor": sensor, "Fault": fault, "Share": share,
                         "CurrentAlarm": alarm, **votes, "Alarm": verdict.alarm, "NamedAt": verdict.named,
                         "Named": verdict.sensor, "Way": verdict.way, "FilterError": verdict.error,
                         "ReadingError": (run["Speed"] - truth)[after].abs().median() * isolate.KMH})
    return pd.DataFrame(rows)


def shared_trials(group: list[isolate.Car], watched: list[Watched], levels: dict[str, float],
                  earlier: tuple[dict, dict], count: int) -> pd.DataFrame:
    """The same, with the cars split between processors. Each car has its own fixed random numbers."""
    with ProcessPoolExecutor() as pool:
        parts = [pool.submit(trials, car, w, levels, earlier, count, seed) for seed, (car, w) in enumerate(zip(group, watched))]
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
    return table.groupby(["Version", "Sensor", "Fault", "Share"], sort=False).agg(
        Faults=("Alarm", "size"), CurrentSeconds=("CurrentAlarm", "median"), CurrentIn60=("CurrentIn60", "mean"),
        VotedEver=("VoteRight", "count"), VoteRight=("VoteRight", "mean"), VoteRightIn60=("VoteRightIn60", "mean"),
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
        bars = [(-0.2, "VoteRightIn60", GREY, "Earlier check, then a simple vote"),
                (0.2, "RightIn60", BLUE, "Kalman filters")]
        if sensor == "Position":  # the earlier check never looks at it
            bars = [(0, *bars[1][1:])]
        for offset, column, colour, label in bars:
            ax.barh(at + offset, rows[column], 0.36, color=colour, label=label)
            for y, share in zip(at + offset, rows[column]):
                ax.text(share + 0.01, y, f"{share:.0%}", va="center", fontsize=9, color=INK)
        ax.set_yticks(at, [names[fault] for fault in rows["Fault"]], color=INK)
        ax.invert_yaxis()
        ax.set_title(f"{sensor} fails", loc="left", fontsize=11, color=INK)
        ax.set_xlim(0, 1.08)
        ax.xaxis.set_major_formatter(lambda x, _: f"{x:.0%}")
        ax.grid(axis="x", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, colors=INK)
    axes[-1].set_xlabel("Faults put down to the right sensor within a minute", color=MUTED)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper center", ncols=2, frameon=False,
               labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--faults", type=int, default=3, help="faults of each kind per car")
    parser.add_argument("--tune", action="store_true", help="look only at the 2024 races, and leave the tests alone")
    args = parser.parse_args()

    known = cars(**SETTING) + cars(2025, FIRST_TEST[2025], DRIVERS[2025])
    healthy = watch(known)
    level, earlier = set_level(healthy), earlier_levels(known)
    print(f"Alarm level {level:.1f}, from {len(known)} cars\n{pd.DataFrame(earlier).round(2)}")
    groups = {"Setting": known} if args.tune else {
        f"{year} races": cars(year, circuits, DRIVERS[year]) for year, circuits in SECOND_TEST.items()}
    tables, wrong = [], []
    for name, group in groups.items():
        watched = healthy if group is known else watch(group)
        alarms = false_alarms(group, watched, level, earlier)
        wrong.append(alarms.assign(Test=name))
        print(f"\n{name}: {len(group)} cars, {alarms['Hours'].sum():.0f} hours. False alarms: "
              f"{alarms['Current'].sum()} earlier check, {alarms['Kalman'].sum()} Kalman filters")
        same = sensors.alarm_level([(w.run["Time"].to_numpy(), w.score) for w in watched], int(alarms["Current"].sum()))
        levels = {"As planned": level, "Same false alarms": same}
        print(f"Level for the same number of false alarms: {same:.1f}")
        tables.append(shared_trials(group, watched, levels, earlier, args.faults).assign(Test=name))
        print(summary(tables[-1]).round(2).to_string(index=False))
        if args.tune:
            tables[-1] = tables[-1][tables[-1]["Version"] == "As planned"]
            for window in WINDOWS:
                voted = tables[-1][tables[-1][f"Vote{window}"] != ""]
                print(window, round((voted[f"Vote{window}"] == voted["Sensor"]).mean(), 3), len(voted))
    if args.tune:
        return

    results = HERE / "results"
    kinds = pd.concat([summary(table).assign(Test=name) for name, table in zip(groups, tables)])
    everything = pd.concat(tables)
    named = everything[everything["Named"] != ""]
    mixed = named.groupby(["Test", "Version", "Sensor", "Named"]).size().unstack(fill_value=0).reset_index()
    for name, frame in {"which-sensor": kinds, "which-sensor-named": mixed,
                        "which-sensor-false-alarms": pd.concat(wrong)}.items():
        frame.round(3).to_csv(results / f"{name}.csv", index=False)
    pd.DataFrame({"Level": [level], "Cars": [len(known)]}).round(3).to_csv(results / "which-sensor-level.csv", index=False)
    pd.DataFrame(earlier, index=["Usual", "Unusual"]).round(3).to_csv(results / "which-sensor-earlier-levels.csv")
    print(mixed.to_string(index=False))
    plot(kinds[(kinds["Test"] == "2025 races") & (kinds["Version"] == "Same false alarms")], SITE_FIGURE)


if __name__ == "__main__":
    main()
