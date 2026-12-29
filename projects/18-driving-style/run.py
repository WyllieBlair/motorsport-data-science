"""Analyse how a driver takes each corner, from their own iRacing laps.

Laps come from CSV files exported from Garage 61, or straight from its API. Only
measures and charts are written to results/ and docs/assets/, never the lap files.

Usage: python run.py --laps ../../data/garage61/bathurst
       python run.py --track "Mount Panorama" --car "Supercar"
       python run.py --made-up OUTPUT_FOLDER   (a preview from made-up laps)
"""

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab import driving, garage61

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
NAVY, TEAL, WHITE, ACCENT, GRID = "#001F27", "#025F73", "#F8F8FF", "#F2A61A", "#DCE4EA"
AROUND = 60  # metres shown either side of a corner's braking and exit


def style(ax, axis: str = "y") -> None:
    ax.set_facecolor(WHITE)
    ax.grid(axis=axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=NAVY)


def finish(fig, path: Path, made_up: bool) -> None:
    if made_up:
        fig.text(0.5, 0.5, "MADE-UP LAPS", fontsize=54, color=NAVY, alpha=0.13, rotation=25,
                 ha="center", va="center", fontweight="bold")
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def plot_overview(laps, places: pd.DataFrame, table: pd.DataFrame, corners: pd.DataFrame, title: str,
                  path: Path, made_up: bool) -> None:
    fig = plt.figure(figsize=(10, 7), layout="constrained", facecolor=WHITE)
    grid = fig.add_gridspec(2, 2, height_ratios=[1, 1.2])
    top, left, right = fig.add_subplot(grid[0, :]), fig.add_subplot(grid[1, 0]), fig.add_subplot(grid[1, 1])
    distance, speeds = driving.on_grid(laps, "speed")
    typical = 3.6 * np.median(speeds, axis=0)
    style(top)
    top.plot(distance / 1000, typical, color=TEAL, lw=2)
    for c in places.itertuples():
        top.annotate(c.Corner, (c.Slowest / 1000, np.interp(c.Slowest, distance, typical)), xytext=(0, -14),
                     textcoords="offset points", ha="center", color=NAVY, fontweight="bold")
    top.set_ylim(typical.min() - 0.18 * np.ptp(typical))
    top.set_xlim(0, distance[-1] / 1000)
    top.set_title("Typical speed, km/h, with corners numbered", loc="left", color=NAVY, fontsize=11)
    top.set_xlabel("Distance round the lap, km", color=NAVY)

    y = np.arange(len(corners))
    style(left, "x")
    left.barh(y, corners["WithinReach"], height=0.6, color=TEAL)
    for at, value in zip(y, corners["WithinReach"]):
        left.annotate(f"{value:.2f}", (value, at), xytext=(4, 0), textcoords="offset points", va="center", color=NAVY)
    left.set_title("Typical time lost to the driver's own best, seconds", loc="left", color=NAVY, fontsize=11)
    left.margins(x=0.12)

    style(right, "x")
    change = table["BrakePoint"] - table.groupby("Corner")["BrakePoint"].transform("median")
    right.axvline(0, color=NAVY, lw=1)
    quickest = table["Lap"] == 1
    for rows, colour, size, name in ((~quickest, TEAL, 36, "Other laps"), (quickest, ACCENT, 70, "Quickest lap")):
        right.scatter(-change[rows], table["Corner"][rows] - 1, s=size, color=colour, edgecolor=WHITE, lw=1,
                      label=name, zorder=3)
    right.set_title("Braking point, metres earlier (−) or later (+) than usual", loc="left", color=NAVY, fontsize=11)
    right.legend(frameon=False, labelcolor=NAVY, ncols=2, loc="upper center", bbox_to_anchor=(0.5, -0.08))
    for ax in (left, right):
        ax.set_yticks(y, [f"Corner {n}" for n in corners["Corner"]])
        ax.set_ylim(len(corners) - 0.5, -0.5)
    fig.suptitle(title, color=NAVY, fontweight="bold", x=0.01, ha="left")
    finish(fig, path, made_up)


def plot_corner(laps, corner, brake_point: float, title: str, path: Path, made_up: bool) -> None:
    """Every lap's inputs through one corner, laid over each other."""
    brake_point = 0 if np.isnan(brake_point) else brake_point
    low = max(corner.Slowest - brake_point - AROUND, 0)
    high = min(corner.Slowest + 2 * AROUND + 40, corner.End)
    fig, axes = plt.subplots(4, 1, figsize=(10, 8), sharex=True, layout="constrained", facecolor=WHITE)
    panels = (("speed", 3.6, "Speed, km/h"), ("brake", 100, "Brake, %"), ("throttle", 100, "Throttle, %"),
              ("steering", np.degrees(1), "Steering wheel, degrees"))
    ranked = sorted(laps, key=lambda lap: lap.seconds)
    for ax, (channel, scale, label) in zip(axes, panels):
        style(ax)
        for lap in ranked[:0:-1]:
            ax.plot(lap.distance - corner.Slowest, scale * getattr(lap, channel), color=TEAL, lw=1, alpha=0.4)
        best = ranked[0]
        ax.plot(best.distance - corner.Slowest, scale * getattr(best, channel), color=ACCENT, lw=2.4)
        ax.axvline(0, color=NAVY, lw=0.8, ls=":")
        ax.set_title(label, loc="left", color=NAVY, fontsize=11)
        inside = [scale * getattr(lap, channel)[(lap.distance >= low) & (lap.distance <= high)] for lap in laps]
        bottom, top = min(map(np.min, inside)), max(map(np.max, inside))
        ax.set_ylim(bottom - 0.06 * (top - bottom), top + 0.06 * (top - bottom))
    axes[-1].set_xlim(low - corner.Slowest, high - corner.Slowest)
    axes[-1].set_xlabel("Metres from the slowest point of the corner", color=NAVY)
    axes[0].plot([], [], color=ACCENT, lw=2.4, label="Quickest lap")
    axes[0].plot([], [], color=TEAL, lw=1, alpha=0.6, label="Other laps")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper right", ncols=2, frameon=False,
               labelcolor=NAVY)
    fig.suptitle(title, color=NAVY, fontweight="bold", x=0.01, ha="left")
    finish(fig, path, made_up)


def made_up_files(folder: Path) -> dict[Path, None]:
    sys.path.insert(0, str(ROOT / "tests"))
    from made_up_laps import varied

    paths = {}
    for i, table in enumerate(varied()[1], 1):
        paths[folder / f"made-up-lap-{i}.csv"] = None
        table.to_csv(folder / f"made-up-lap-{i}.csv", index=False)
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--laps", type=Path, help="folder of lap CSV files exported from Garage 61")
    source.add_argument("--track", help="track name, to fetch laps from the Garage 61 API")
    source.add_argument("--made-up", type=Path, help="write a labelled preview from made-up laps to this folder")
    parser.add_argument("--car", help="car name, needed with --track")
    parser.add_argument("--title", default="Driving style")
    args = parser.parse_args()
    if args.track and not args.car:
        parser.error("--track also needs --car")

    results, assets, title = HERE / "results", ROOT / "docs" / "assets", args.title
    if args.made_up:
        results = assets = args.made_up.resolve()
        if results.is_relative_to(ROOT):  # keeps made-up results out of the site and the repository
            parser.error("choose a folder outside the repository for made-up laps")
        title = "Preview from made-up laps"
    results.mkdir(parents=True, exist_ok=True)
    if args.made_up:
        files = made_up_files(results)
    elif args.track:
        files = garage61.fetch(args.track, args.car)
    else:
        files = dict.fromkeys(sorted(args.laps.glob("*.csv")))

    laps = driving.load_all(files)
    places = driving.corners(laps)
    table = driving.measure_all(laps, places)
    corners, habits = driving.summary(table), driving.habits(table)
    corners.round(3).to_csv(results / "corners.csv", index=False)
    habits.round(4).to_csv(results / "habits.csv", index=False)
    plot_overview(laps, places, table, corners, title, assets / "driving-style.png", bool(args.made_up))
    worst = int(corners["WithinReach"].to_numpy().argmax())
    corner = places.iloc[worst]
    plot_corner(laps, corner, table.loc[table["Corner"] == corner["Corner"], "BrakePoint"].max(),
                f"{title}: corner {int(corner['Corner'])}, where most time is lost",
                assets / "driving-style-corner.png", bool(args.made_up))

    seconds = np.array([lap.seconds for lap in laps])
    print(f"Laps used {len(laps)} of {len(files)}, best {seconds.min():.3f}, typical {np.median(seconds):.3f}")
    print(f"Best of every corner joined up: {table.groupby('Corner')['Time'].min().sum():.3f}")
    print(corners.round(2).to_string(index=False), habits.round(3).to_string(index=False), sep="\n")


if __name__ == "__main__":
    main()
