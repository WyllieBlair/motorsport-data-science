"""Analyse how a driver takes each corner, from their own iRacing laps.

Laps come from CSV files exported from Garage 61, or straight from its API. Only
measures and charts are written to results/ and docs/assets/, never the lap files.

Usage: python run.py --laps ../../data/garage61/bathurst
       python run.py --laps FOLDER --reference BEST_LAP.csv
       python run.py --track "Mount Panorama" --car "Supercar"
       python run.py --made-up OUTPUT_FOLDER   (a preview from made-up laps)
"""

import argparse
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab import breakdown, driving, garage61

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
NAVY, TEAL, WHITE, ACCENT, GRID = "#001F27", "#025F73", "#F8F8FF", "#F2A61A", "#DCE4EA"
DETAIL = {"YawRate", "Lat", "Lon", "ABSActive"}  # columns needed to say why time was lost
SHORT = {"CarriedIn": "Speed\ncarried in", "BrakingPoint": "Lift and\nbrake point", "Pressure": "Brake\npressure",
         "Response": "Car's\nresponse", "Release": "Brake\nrelease", "Rolling": "Coasting", "Throttle": "Throttle",
         "Distance": "Longer\nline", "Lost": "Total"}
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


def plot_overview(laps, places: pd.DataFrame, table: pd.DataFrame, corners: pd.DataFrame, gaps, names: list[str],
                  title: str, path: Path, made_up: bool) -> None:
    """Where time goes and why. With no reference lap, the driver's own best corners stand in for one."""
    fig = plt.figure(figsize=(10, 8), layout="constrained", facecolor=WHITE)
    grid = fig.add_gridspec(2, 2, height_ratios=[1, 1.6])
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
    lost = corners["WithinReach"] if gaps is None else gaps["Lost"]
    style(left, "x")
    left.barh(y, lost, height=0.6, color=TEAL)
    for at, value in zip(y, lost):
        left.annotate(f"{value:.2f}", (max(value, 0), at), xytext=(4, 0), textcoords="offset points", va="center",
                      color=NAVY)
    left.set_title("Typical time lost to " + ("own best corners" if gaps is None else "best lap") + ", seconds",
                   loc="left", color=NAVY, fontsize=11)
    left.margins(x=0.14)
    left.axvline(0, color=NAVY, lw=1)

    style(right, "x")
    if gaps is None:
        change = table.groupby("Corner")["BrakePoint"].transform("median") - table["BrakePoint"]
        right.set_title("Braking point, metres earlier (−) or later (+) than usual", loc="left", color=NAVY,
                        fontsize=11)
        quickest = table["Lap"] == 1
        dots = ((~quickest, TEAL, 36, "Other laps"), (quickest, ACCENT, 70, "Quickest lap"))
    else:
        change = table["MinSpeed"] - table["Corner"].map(gaps.set_index("Corner")["MinSpeedReference"])
        right.set_title("Slowest speed against best lap, km/h", loc="left", color=NAVY, fontsize=11)
        dots = ((table["Lap"] > 0, TEAL, 36, "Each lap"),)
    right.axvline(0, color=ACCENT if gaps is not None else NAVY, lw=2 if gaps is not None else 1,
                  label="Best lap" if gaps is not None else None)
    for rows, colour, size, name in dots:
        right.scatter(change[rows], table["Corner"][rows] - 1, s=size, color=colour, edgecolor=WHITE, lw=1,
                      label=name, zorder=3)
    right.legend(frameon=False, labelcolor=NAVY, ncols=2, loc="upper center", bbox_to_anchor=(0.5, -0.06))
    left.set_yticks(y, [f"{n}  {name}" for n, name in zip(corners["Corner"], names)])
    right.set_yticks(y, corners["Corner"])
    for ax in (left, right):
        ax.set_ylim(len(corners) - 0.5, -0.5)
    fig.suptitle(title, color=NAVY, fontweight="bold", x=0.01, ha="left")
    finish(fig, path, made_up)


def plot_corner(laps, reference, traces, corner, brake_point: float, title: str, path: Path, made_up: bool) -> None:
    """Every lap's inputs through one corner, with the reference or quickest lap picked out."""
    brake_point = 0 if np.isnan(brake_point) else brake_point
    low = max(corner.Slowest - brake_point - AROUND, 0)
    high = min(corner.Slowest + 2 * AROUND + 40, corner.End)
    count = 6 if traces else 4
    fig, axes = plt.subplots(count, 1, figsize=(10, 2 * count), sharex=True, layout="constrained", facecolor=WHITE)
    panels = (("speed", 3.6, "Speed, km/h"), ("brake", 100, "Brake, %"), ("throttle", 100, "Throttle, %"),
              ("steering", np.degrees(1), "Steering wheel, degrees"))
    best = reference or min(laps, key=lambda lap: lap.seconds)
    others = [lap for lap in laps if lap is not best]
    for ax, (channel, scale, label) in zip(axes, panels):
        style(ax)
        for lap in others:
            ax.plot(lap.distance - corner.Slowest, scale * getattr(lap, channel), color=TEAL, lw=1, alpha=0.4)
        ax.plot(best.distance - corner.Slowest, scale * getattr(best, channel), color=ACCENT, lw=2.4)
        ax.axvline(0, color=NAVY, lw=0.8, ls=":")
        ax.set_title(label, loc="left", color=NAVY, fontsize=11)
        inside = [
            scale * getattr(lap, channel)[(lap.distance >= low) & (lap.distance <= high)] for lap in [best, *others]
        ]
        bottom, top = min(map(np.min, inside)), max(map(np.max, inside))
        ax.set_ylim(bottom - 0.06 * (top - bottom), top + 0.06 * (top - bottom))
    if traces:
        others, faster = traces
        start = int(corner.Start / breakdown.GRID)
        inside = slice(max(int(low / breakdown.GRID), start), int(high / breakdown.GRID))
        for ax, label in ((axes[4], "Time lost since the corner began, seconds"),
                          (axes[5], "Metres to the left (+) or right (−) of the best lap's line")):
            style(ax)
            ax.axhline(0, color=ACCENT, lw=2.4)
            ax.axvline(0, color=NAVY, lw=0.8, ls=":")
            ax.set_title(label, loc="left", color=NAVY, fontsize=11)
        for lap in others:
            behind = (lap.t - lap.t[start]) - (faster.t - faster.t[start])
            axes[4].plot(lap.s[inside] - corner.Slowest, behind[inside], color=TEAL, lw=1, alpha=0.6)
            axes[5].plot(lap.s[inside] - corner.Slowest, breakdown.offset(lap, faster)[inside], color=TEAL, lw=1,
                         alpha=0.6)
    axes[-1].set_xlim(low - corner.Slowest, high - corner.Slowest)
    axes[-1].set_xlabel("Metres from the slowest point of the corner", color=NAVY)
    axes[0].plot([], [], color=ACCENT, lw=2.4, label="Best lap" if reference else "Quickest lap")
    axes[0].plot([], [], color=TEAL, lw=1, alpha=0.6, label="The laps studied" if reference else "Other laps")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper right", ncols=2, frameon=False,
               labelcolor=NAVY)
    fig.suptitle(title, color=NAVY, fontweight="bold", x=0.01, ha="left")
    finish(fig, path, made_up)


def plot_causes(causes: pd.DataFrame, names: list[str], title: str, path: Path, made_up: bool) -> None:
    """Average seconds lost to each cause in each corner. Every row adds up to its total."""
    shown = causes[list(SHORT)].to_numpy()
    fig, ax = plt.subplots(figsize=(10, 5.6), layout="constrained", facecolor=WHITE)
    colours = matplotlib.colors.LinearSegmentedColormap.from_list("loss", [TEAL, "#E6EAEC", ACCENT])
    limit = np.abs(shown).max()
    ax.pcolormesh(np.arange(len(SHORT) + 1), np.arange(len(names) + 1), shown, cmap=colours, vmin=-limit, vmax=limit,
                  edgecolor=WHITE, lw=3)
    for (row, column), value in np.ndenumerate(shown):
        text = "0" if abs(value) < 0.005 else f"{value:+.2f}".replace("-", "−")
        ax.text(column + 0.5, row + 0.5, text, ha="center", va="center", fontsize=10,
                color=WHITE if value < -0.6 * limit else NAVY,
                fontweight="bold" if column == len(SHORT) - 1 else "normal")
    ax.axvline(len(SHORT) - 1, color=NAVY, lw=1.5)
    ax.set_xticks(np.arange(len(SHORT)) + 0.5, SHORT.values())
    ax.set_yticks(np.arange(len(names)) + 0.5, [f"{n}  {name}" for n, name in enumerate(names, 1)])
    ax.xaxis.tick_top()
    ax.invert_yaxis()
    ax.tick_params(length=0, colors=NAVY)
    ax.spines[:].set_visible(False)
    ax.set_xlabel("Average seconds against the lap compared with. Orange lost time and teal gained it.\n"
                  "Read the braking columns together: arriving slower also means less braking is needed.", color=NAVY)
    fig.suptitle(title, color=NAVY, fontweight="bold", x=0.01, ha="left")
    finish(fig, path, made_up)


def explain(files: dict, reference: Path, laps, places: pd.DataFrame, results: Path) -> tuple:
    """Why each corner was slower than on the reference lap. None if the files lack the detail."""
    length = laps[0].distance[-1]
    kept = {round(lap.seconds, 3) for lap in laps}
    traces = []
    for path, seconds in [*files.items(), (reference, lap_time(reference))]:
        table = driving.read(path)
        if table is None or not DETAIL <= set(table):
            continue
        seconds = seconds or len(table) / driving.sample_rate(table)
        if path == reference or round(seconds, 3) in kept:
            traces.append(breakdown.trace(table, seconds, length))
            best = traces[-1] if path == reference else None
    if not traces or best is None or len(traces) < 2:
        return None, None, None
    others, model = [t for t in traces if t is not best], breakdown.brake_model(traces)
    corners = list(places.itertuples())
    # The reference may come from another session, so the quickest lap studied is also used as one: same conditions.
    quickest = min(others, key=lambda lap: lap.t[-1])
    causes, same = (
        pd.DataFrame([{"Corner": c.Corner, **breakdown.ledger(lap, target, c, model)}
                      for lap in others if lap is not target for c in corners]).groupby("Corner").mean().reset_index()
        for target in (best, quickest)
    )
    causes.round(3).to_csv(results / "causes.csv", index=False)
    same.round(3).to_csv(results / "causes-same-session.csv", index=False)
    middle = pd.DataFrame([{"Corner": c.Corner, "Best": lap is best, **breakdown.middle(lap, best, c)}
                           for lap in traces for c in corners])
    middle = middle.groupby(["Corner", "Best"]).mean().unstack()
    middle.columns = [name + ("Best" if is_best else "") for name, is_best in middle.columns]
    middle.round(2).to_csv(results / "line-and-grip.csv")
    breakdown.abs_effect(traces).round(2).to_csv(results / "abs-and-pressure.csv", index=False)
    used = pd.DataFrame([{"Lap": "Best" if lap is best else "Studied", **breakdown.abs_use(lap)} for lap in traces])
    used = used.groupby("Lap").mean()
    used.round(2).to_csv(results / "abs-use.csv")
    print(causes[["Corner", "Lost", *breakdown.CAUSES]].round(2).to_string(index=False),
          middle.round(2).to_string(), used.round(2).to_string(), sep="\n")
    return causes, same, (others, best)


def lap_time(path: Path) -> float | None:
    """The lap time Garage 61 puts in the file name, such as 01.40.365."""
    found = re.search(r"(?<!\d)(\d\d)\.(\d\d)\.(\d{3})(?!\d)", path.name)
    return 60 * int(found[1]) + int(found[2]) + int(found[3]) / 1000 if found else None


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
    parser.add_argument("--reference", type=Path, help="another lap file to compare with, such as the driver's best")
    parser.add_argument("--names", default="", help="corner names in lap order, separated by commas")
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
        files = {path: lap_time(path) for path in sorted(args.laps.glob("*.csv"))}

    laps = driving.load_all(files)
    places = driving.corners(laps)
    table = driving.measure_all(laps, places)
    corners, habits = driving.summary(table), driving.habits(table)
    names = [n.strip() for n in args.names.split(",")] if args.names else [f"Corner {n}" for n in corners["Corner"]]
    if len(names) != len(corners):
        parser.error(f"found {len(corners)} corners, but --names lists {len(names)}")
    reference = gaps = causes = traces = None
    if args.reference:
        reference = driving.load(args.reference, lap_time(args.reference))
        if reference is None:
            parser.error("the reference file is not a full lap")
        gaps = driving.against(reference, laps, places, table)
        gaps.round(3).to_csv(results / "against-best.csv", index=False)
        causes, same, traces = explain(files, args.reference, laps, places, results)
        if causes is not None:
            plot_causes(causes, names, f"{title}: what the time was lost to", assets / "driving-style-causes.png",
                        bool(args.made_up))
            plot_causes(same, names, f"{title}: against the quickest lap of the same session",
                        assets / "driving-style-same-session.png", bool(args.made_up))
    corners.round(3).to_csv(results / "corners.csv", index=False)
    habits.round(4).to_csv(results / "habits.csv", index=False)
    plot_overview(laps, places, table, corners, gaps, names, title, assets / "driving-style.png", bool(args.made_up))
    worst = int((corners["WithinReach"] if gaps is None else gaps["Lost"]).idxmax())
    corner = places.iloc[worst]
    plot_corner(laps, reference, traces, corner, table.loc[table["Corner"] == corner["Corner"], "BrakePoint"].max(),
                f"{title}: {names[worst]}, where most time is lost",
                assets / "driving-style-corner.png", bool(args.made_up))

    seconds = np.array([lap.seconds for lap in laps])
    print(f"Laps used {len(laps)} of {len(files)}, best {seconds.min():.3f}, typical {np.median(seconds):.3f}")
    print(f"Best of every corner joined up: {table.groupby('Corner')['Time'].min().sum():.3f}")
    if gaps is not None:
        print(f"Reference {reference.seconds:.3f}", gaps.round(2).to_string(index=False), sep="\n")
    print(corners.round(2).to_string(index=False), habits.round(3).to_string(index=False), sep="\n")


if __name__ == "__main__":
    main()
