"""Find the shortest, smoothest and fastest lines, and see which one real cars follow.

Starts from the car fitted by the lap time simulation (projects/09-what-makes-a-lap-fast/lap-time-simulation)
and adds a limit on how quickly it changes direction. Writes tables to results/, the
figures to docs/assets/ and lines for the interactive map, which compare_cars.py finishes.

Usage: python run.py [--example Hungaroring]
"""

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import partial
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # each circuit already has its own process

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab import carfit, lines, tracks
from racelab.laptime import Car

NAMES = ["Centre", "Shortest", "Smoothest", "Fastest"]
FITTED = [*carfit.FITTED, "agility"]
START_AGILITY = 2.5  # rad/s2, where the fit starts
WINDOW = 130  # metres of track drawn either side of the middle of the corner

HERE = Path(__file__).parent
CAR = HERE.parent / "lap-time-simulation" / "results"
ASSETS = HERE.parents[2] / "docs" / "assets"
MAP = HERE.parents[2] / "docs" / "racing-line" / "circuits"
NAVY, DARK, WHITE, ACCENT, GRID = "#111111", "#404040", "#ffffff", "#ed2024", "#dedede"
COLOURS = {"Shortest": "#8c8c8c", "Smoothest": ACCENT, "Fastest": DARK}


def marked(circuit: carfit.Circuit) -> lines.Track:
    """The track, marked where DRS was open on the pole lap."""
    track = lines.load(circuit.name)
    return replace(track, flap=circuit.on(track.centre).flap)


def solve(circuit: carfit.Circuit, car: Car) -> tuple[dict, dict[str, np.ndarray]]:
    """The offset of each line from the centre line, and one row of results."""
    track, density = marked(circuit), circuit.density
    centre, short, smooth = np.zeros(len(track.centre)), lines.shortest(track), lines.smoothest(track)
    # A search stops at the nearest good line, so start in three places.
    fast, tried = lines.fastest(track, car, density, [lines.blend(track, car, density, short, smooth), centre, short])
    offsets = dict(zip(NAMES, [centre, short, smooth, fast]))
    row = {"Circuit": circuit.name, "SearchSpread": max(tried) - min(tried)}
    for name, offset in offsets.items():
        row[f"Time {name}"] = float(lines.times(track, offset[:, None], car, density)[0])
        row[f"Length {name}"] = float(lines.geometry(track, offset[:, None])[0].sum())
        row[f"Weave {name}"] = float(lines.weave(track, offset[:, None])[0])
    row["JoiningGained"] = min(tried) - row["Time Fastest"]
    published = tracks.resample(tracks.read("racelines", circuit.name), lines.STEP)
    row["FromPublished"] = float(np.median(distance(track.points(offsets["Smoothest"]), published)))
    row["FastestFromSmoothest"] = float(np.abs(offsets["Fastest"] - offsets["Smoothest"]).mean())
    return row, offsets


def distance(points: np.ndarray, line: np.ndarray) -> np.ndarray:
    """From each point to the nearest place on a closed line."""
    after = np.roll(line, -1, axis=0) - line
    gap = points[:, None] - line
    part = np.clip((gap * after).sum(axis=2) / (after**2).sum(axis=1), 0, 1)
    return np.linalg.norm(gap - part[..., None] * after, axis=2).min(axis=1)


def against_real(name: str, circuits: list[carfit.Circuit], offsets: list[dict]) -> dict:
    """Fit the car afresh on one kind of line, and see how well it explains real pole laps.

    Each line gets its own best car, so the fastest line has no head start for
    having been found with one car in particular.
    """
    placed = [c.on(tracks.resample(lines.load(c.name).points(o[name]), carfit.STEP))
              for c, o in zip(circuits, offsets)]
    rows = []
    for i, c in enumerate(placed):
        speed = c.simulate(carfit.fit(placed[:i] + placed[i + 1:], Car(agility=START_AGILITY), FITTED))
        rows.append((3.6 * np.sqrt(((c.compare(speed) - c.speed) ** 2).mean()),
                     100 * abs(carfit.lap_time(speed, c.step) / c.pole - 1)))
    speed_error, time_error = np.mean(rows, axis=0)
    return {"Line": name, "SpeedError": speed_error, "LapTimeErrorPercent": time_error}


def slug_of(name: str) -> str:
    return name.lower().replace(" ", "-")


def timed(track: lines.Track, offset: np.ndarray, car: Car, density: float) -> dict:
    """Speed in km/h at each point of a line, and seconds since the start."""
    step = lines.geometry(track, offset[:, None])[0][:, 0]
    speed = lines.speed(track, offset, car, density)
    passed = np.cumsum(2 * step / (speed + np.roll(speed, -1)))
    return {"speed": (3.6 * speed).round(1).tolist(), "time": [0.0, *passed.round(3).tolist()]}


def write_map(circuit: carfit.Circuit, offsets: dict) -> None:
    """What compare_cars.py needs to finish the interactive map's file for one circuit."""
    MAP.mkdir(parents=True, exist_ok=True)
    data = {"name": circuit.name, "source": "tum", "density": circuit.density,
            "flap": marked(circuit).flap.astype(int).tolist(),
            "offsets": {"F1" if n == "Fastest" else n: offsets[n].round(2).tolist() for n in COLOURS}}
    (MAP / f"{slug_of(circuit.name)}.json").write_text(json.dumps(data) + "\n", encoding="utf-8")


def style(ax, axis: str) -> None:
    ax.set_facecolor(WHITE)
    ax.grid(axis=axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=NAVY)


def plot_corner(circuit: carfit.Circuit, offsets: dict, car: Car, path: Path, narrow: bool = False) -> None:
    track = marked(circuit)
    speeds = {n: 3.6 * lines.speed(track, offsets[n], car, circuit.density) for n in COLOURS}
    # Centre the drawing where the fastest line gains most on the smoothest within 200 m.
    slower = 1 / speeds["Smoothest"] - 1 / speeds["Fastest"]
    middle = int(np.argmax(tracks.smooth(slower, lines.STEP, 60)))
    n, reach = len(track.centre), int(WINDOW / lines.STEP)
    near = np.arange(middle - reach, middle + reach + 1) % n

    fig = plt.figure(figsize=(10, 9 if narrow else 5.4), layout="constrained", facecolor=WHITE)
    if narrow:  # one above another, for phones
        left, place, right = (fig.add_subplot(part) for part in fig.add_gridspec(3, 1, height_ratios=[1.7, 1, 1]))
    else:
        grid = fig.add_gridspec(2, 2, width_ratios=[1, 1.9])
        left, place, right = fig.add_subplot(grid[:, 0]), fig.add_subplot(grid[0, 1]), fig.add_subplot(grid[1, 1])
    outer, inner = (track.points(edge)[near] for edge in (track.high + lines.HALF_CAR, track.low - lines.HALF_CAR))
    left.fill(*np.vstack([outer, inner[::-1]]).T, color="#e6e2ef", lw=0)
    along = (np.arange(len(near)) - reach) * lines.STEP
    place.fill_between(along, track.low[near] - lines.HALF_CAR, track.high[near] + lines.HALF_CAR,
                       color="#e6e2ef", lw=0)
    for ax in (place, right):
        style(ax, "y")
        ax.set_xlim(along[0], along[-1])
    for name, colour in COLOURS.items():
        left.plot(*track.points(offsets[name])[near].T, color=colour, lw=1.8, label=name)
        place.plot(along, offsets[name][near], color=colour, lw=2.4)
        right.plot(along, speeds[name][near], color=colour, lw=2.4)
    ahead = track.centre[near]
    left.annotate("", ahead[9], ahead[1], arrowprops={"arrowstyle": "-|>", "color": NAVY, "lw": 2}, zorder=5)
    left.set_aspect("equal")
    left.axis("off")
    place.tick_params(labelbottom=False)
    place.set_ylim(track.low[near].min() - 1.2, track.high[near].max() + 1.2)
    place.set_ylabel("Place across the track,\nmetres left of centre", color=NAVY)
    right.set_xlabel("Distance from the middle of the drawing, metres", color=NAVY)
    right.set_ylabel("Speed, km/h", color=NAVY)
    fig.legend(*left.get_legend_handles_labels(), loc="outside upper left", ncols=3, frameon=False, labelcolor=NAVY)
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def plot_losses(table: pd.DataFrame, path: Path) -> None:
    loss = table.set_index("Circuit")[[f"Time {n}" for n in NAMES]]
    loss = loss.sub(loss["Time Fastest"], axis=0).sort_values("Time Smoothest", ascending=False)
    y = np.arange(len(loss))
    fig, ax = plt.subplots(figsize=(8, 1.6 + 0.36 * len(loss)), layout="constrained", facecolor=WHITE)
    style(ax, "x")
    for name, marker in (("Smoothest", "D"), ("Shortest", "o")):
        ax.scatter(loss[f"Time {name}"], y, s=60, color=COLOURS[name], marker=marker, edgecolor=NAVY,
                   linewidth=0.8, zorder=3, label=f"{name} line")
        for at, value in zip(y, loss[f"Time {name}"]):
            ax.annotate(f"{value:.1f}", (value, at), xytext=(7, 0), textcoords="offset points", va="center",
                        fontsize=9, color=NAVY)
    ax.axvline(0, color=DARK, lw=3, label="Fastest line")
    ax.set_yticks(y, loss.index)
    ax.set_xlabel("Seconds a lap slower than the fastest line", color=NAVY)
    fig.legend(loc="outside upper left", ncols=3, frameon=False, labelcolor=NAVY)
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--example", default="Hungaroring")
    args = parser.parse_args()

    car = Car(**pd.read_csv(CAR / "car.csv", index_col="Property")["Value"])
    used = pd.read_csv(CAR / "validation.csv")
    names = list(used["Circuit"])
    with ProcessPoolExecutor() as pool:
        circuits = list(pool.map(carfit.load, names, used["Year"]))
        car = carfit.fit(circuits, replace(car, agility=START_AGILITY), FITTED)
        solved = list(pool.map(solve, circuits, [car] * len(names)))
        table, offsets = pd.DataFrame([row for row, _ in solved]), [o for _, o in solved]
        real = pd.DataFrame(pool.map(partial(against_real, circuits=circuits, offsets=offsets), NAMES))

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    table.round(4).to_csv(results / "lines.csv", index=False)
    real.round(3).to_csv(results / "real.csv", index=False)
    pd.Series({n: getattr(car, n) for n in [*FITTED, "mass"]}).round(4).to_csv(
        results / "car.csv", header=["Value"], index_label="Property")
    for circuit, offset in zip(circuits, offsets):
        write_map(circuit, offset)
    ASSETS.mkdir(parents=True, exist_ok=True)
    i = names.index(args.example)
    plot_corner(circuits[i], offsets[i], car, ASSETS / "racing-line.png")
    plot_losses(table, ASSETS / "racing-line-losses.png")

    print(car)
    print(table.round(3).T.to_string())
    print(real.round(2).to_string(index=False))
    for name in NAMES[:3]:
        lost = table[f"Time {name}"] - table["Time Fastest"]
        print(f"{name}: {lost.mean():.2f} s slower, {lost.min():.2f} to {lost.max():.2f}; length against fastest "
              f"{(table[f'Length {name}'] - table['Length Fastest']).mean():.0f} m")


if __name__ == "__main__":
    main()
