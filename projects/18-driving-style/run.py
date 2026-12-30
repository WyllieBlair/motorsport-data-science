"""Find what costs a driver time in each corner, from their own iRacing laps.

Laps come from the Garage 61 API, or from CSV files exported from its site. Each lap
is compared only with the quickest of its own session, so conditions match. Only
measures and charts are written to results/ and docs/assets/, never the lap files.

Usage: python run.py --track "Dino Ferrari Grand Prix" --car "911 Cup (992.2)"
       python run.py --laps FOLDER            (laps of one session)
       python run.py --made-up OUTPUT_FOLDER  (a preview from made-up laps)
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
NAVY, PURPLE, WHITE, ACCENT, GRID = "#1b1446", "#4a2c9b", "#ffffff", "#ed2024", "#e2ddf0"
DETAIL = {"YawRate", "Lat", "Lon", "ABSActive"}  # columns needed to say why time was lost
SHORT = {"CarriedIn": "Speed\ncarried in", "BrakingPoint": "Lift and\nbrake point", "Pressure": "Brake\npressure",
         "Response": "Car's\nresponse", "Release": "Brake\nrelease", "Rolling": "Coasting", "Throttle": "Throttle",
         "Distance": "Longer\nline", "Lost": "Total"}
FIRST_TOUCH = (300, 120)  # metres before Acque Minerali's slowest point that hold its first touch of the brake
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


def plot_overview(laps, places: pd.DataFrame, table: pd.DataFrame, names: list[str], title: str, path: Path,
                  made_up: bool) -> None:
    """Where time goes, and whether it goes there in every session."""
    fig = plt.figure(figsize=(10, 8), layout="constrained", facecolor=WHITE)
    grid = fig.add_gridspec(2, 1, height_ratios=[1, 1.7])
    top, low = fig.add_subplot(grid[0]), fig.add_subplot(grid[1])
    distance, speeds = driving.on_grid(laps, "speed")
    typical = 3.6 * np.median(speeds, axis=0)
    style(top)
    top.plot(distance / 1000, typical, color=PURPLE, lw=2)
    for c in places.itertuples():
        top.annotate(c.Corner, (c.Slowest / 1000, np.interp(c.Slowest, distance, typical)), xytext=(0, -14),
                     textcoords="offset points", ha="center", color=NAVY, fontweight="bold")
    top.set_ylim(typical.min() - 0.18 * np.ptp(typical))
    top.set_xlim(0, distance[-1] / 1000)
    top.set_title("Typical speed, km/h, with corners numbered", loc="left", color=NAVY, fontsize=11)
    top.set_xlabel("Distance round the lap, km", color=NAVY)

    slower = table[table["Gap"] > 0]
    lost = slower.groupby("Corner")["Lost"].mean()
    y = np.arange(len(lost))
    style(low, "x")
    low.barh(y, lost, height=0.62, color=PURPLE, alpha=0.35, label="Average of all laps")
    looks = (("o", PURPLE), ("D", ACCENT), ("s", NAVY))
    for (session, group), (marker, colour) in zip(slower.groupby("Session", sort=False), looks):
        count = group["Lap"].nunique()
        low.scatter(group.groupby("Corner")["Lost"].mean(), y, marker=marker, color=colour, s=60, edgecolor=WHITE,
                    zorder=3, label=f"{session} ({count} laps)")
    low.axvline(0, color=NAVY, lw=1)
    low.set_title("Average seconds lost to the quickest lap of the same session", loc="left", color=NAVY, fontsize=11)
    low.set_yticks(y, [f"{n}  {name}" for n, name in enumerate(names, 1)])
    low.set_ylim(len(lost) - 0.5, -0.5)
    low.legend(frameon=False, labelcolor=NAVY, ncols=4, loc="upper center", bbox_to_anchor=(0.5, -0.06))
    fig.suptitle(title, color=NAVY, fontweight="bold", x=0.01, ha="left")
    finish(fig, path, made_up)


def plot_corner(laps, traces, corner, brake_point: float, title: str, path: Path, made_up: bool) -> None:
    """Every lap's inputs through one corner, with the quickest lap picked out."""
    brake_point = 0 if np.isnan(brake_point) else brake_point
    low = max(corner.Slowest - brake_point - AROUND, 0)
    high = min(corner.Slowest + 2 * AROUND + 40, corner.End)
    count = 6 if traces else 4
    fig, axes = plt.subplots(count, 1, figsize=(10, 2 * count), sharex=True, layout="constrained", facecolor=WHITE)
    panels = (("speed", 3.6, "Speed, km/h"), ("brake", 100, "Brake, %"), ("throttle", 100, "Throttle, %"),
              ("steering", np.degrees(1), "Steering wheel, degrees"))
    best = min(laps, key=lambda lap: lap.seconds)
    others = [lap for lap in laps if lap is not best]
    for ax, (channel, scale, label) in zip(axes, panels):
        style(ax)
        for lap in others:
            ax.plot(lap.distance - corner.Slowest, scale * getattr(lap, channel), color=PURPLE, lw=1, alpha=0.4)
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
                          (axes[5], "Metres to the left (+) or right (−) of the quickest lap's line")):
            style(ax)
            ax.axhline(0, color=ACCENT, lw=2.4)
            ax.axvline(0, color=NAVY, lw=0.8, ls=":")
            ax.set_title(label, loc="left", color=NAVY, fontsize=11)
        for lap in others:
            behind = (lap.t - lap.t[start]) - (faster.t - faster.t[start])
            axes[4].plot(lap.s[inside] - corner.Slowest, behind[inside], color=PURPLE, lw=1, alpha=0.6)
            axes[5].plot(lap.s[inside] - corner.Slowest, breakdown.offset(lap, faster)[inside], color=PURPLE, lw=1,
                         alpha=0.6)
    axes[-1].set_xlim(low - corner.Slowest, high - corner.Slowest)
    axes[-1].set_xlabel("Metres from the slowest point of the corner", color=NAVY)
    axes[0].plot([], [], color=ACCENT, lw=2.4, label="Quickest lap")
    axes[0].plot([], [], color=PURPLE, lw=1, alpha=0.6, label="Other laps")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper right", ncols=2, frameon=False,
               labelcolor=NAVY)
    fig.suptitle(title, color=NAVY, fontweight="bold", x=0.01, ha="left")
    finish(fig, path, made_up)


def plot_causes(causes: pd.DataFrame, names: list[str], title: str, path: Path, made_up: bool) -> None:
    """Average seconds lost to each cause in each corner. Every row adds up to its total."""
    shown = causes[list(SHORT)].to_numpy()
    fig, ax = plt.subplots(figsize=(10, 5.6), layout="constrained", facecolor=WHITE)
    colours = matplotlib.colors.LinearSegmentedColormap.from_list("loss", [PURPLE, "#e8e5f0", ACCENT])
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
    ax.set_xlabel("Average seconds against the quickest lap of the same session. Red lost time and purple gained it.\n"
                  "Read the braking columns together: arriving slower also means less braking is needed.", color=NAVY)
    fig.suptitle(title, color=NAVY, fontweight="bold", x=0.01, ha="left")
    finish(fig, path, made_up)


def explain(sessions: list[dict], places: pd.DataFrame, results: Path) -> tuple:
    """Why each lap was slower than the quickest of its session. None if the files lack the detail."""
    corners, every, middle, used, traces, drawn = list(places.itertuples()), [], [], [], [], None
    length = sessions[0]["Laps"][0].distance[-1]
    for session in sessions:
        tables = [driving.read(lap.path) for lap in session["Laps"]]
        if not all(DETAIL <= set(table) for table in tables):
            return None, None
        best, *others = [breakdown.trace(table, lap.seconds, length) for table, lap in zip(tables, session["Laps"])]
        model = breakdown.brake_model([best, *others])
        every += [{"Session": session["Date"], "Corner": c.Corner, **breakdown.ledger(lap, best, c, model)}
                  for lap in others for c in corners]
        for lap in (best, *others):
            kind = "Quickest" if lap is best else "Other"
            middle += [{"Corner": c.Corner, "Kind": kind, **breakdown.middle(lap, best, c)} for c in corners]
            used.append({"Kind": kind, **breakdown.abs_use(lap)})
        traces += [best, *others]
        drawn = drawn or (others, best)
    every = pd.DataFrame(every)
    shown = ["Lost", *breakdown.CAUSES]
    causes = every.groupby("Corner")[shown].mean().reset_index()
    causes.round(3).to_csv(results / "causes.csv", index=False)
    by_session = every.groupby(["Session", "Corner"], sort=False)[shown].mean()
    by_session.round(3).to_csv(results / "causes-by-session.csv")
    often = (every[shown] > 0.01).groupby(every["Corner"]).mean()
    often.round(2).to_csv(results / "how-often.csv")
    middle = pd.DataFrame(middle).groupby(["Corner", "Kind"]).mean().unstack()
    middle.columns = [name + kind for name, kind in middle.columns]
    middle.round(2).to_csv(results / "line-and-grip.csv")
    straight = breakdown.abs_effect(traces).round(2)
    straight.to_csv(results / "abs-and-pressure.csv", index=False)
    used = pd.DataFrame(used).groupby("Kind").mean()
    used.round(2).to_csv(results / "abs-use.csv")
    for part in (causes, by_session, often, middle, straight, used):
        print(part.round(2).to_string())
    return causes, drawn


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


def measure_sessions(sessions: list[dict], places: pd.DataFrame) -> pd.DataFrame:
    """Every lap's measures in every corner, with its gap to the quickest lap of its session."""
    length, tables = sessions[0]["Laps"][0].distance[-1], []
    for session in sessions:
        for lap in session["Laps"]:
            lap.distance = lap.distance * length / lap.distance[-1]
        table = driving.measure_all(session["Laps"], places)
        best = table[table["Lap"] == 1].set_index("Corner")["Time"]
        seconds = [lap.seconds for lap in session["Laps"]]
        tables.append(table.assign(
            Session=session["Date"], Lost=table["Time"] - table["Corner"].map(best),
            Gap=table["Lap"].map(lambda n: seconds[n - 1] - seconds[0]),
            Fuel=table["Lap"].map(lambda n: session["Fuel"].get(session["Laps"][n - 1].path, np.nan))))
    return pd.concat(tables, ignore_index=True)


def approach(sessions: list[dict], corner) -> pd.DataFrame:
    """Where the throttle came off and how hard the first touch of the brake was, for a corner braked in two steps."""
    rows = []
    for session in sessions:
        for lap in session["Laps"]:
            before = corner.Slowest - lap.distance
            near = (before > FIRST_TOUCH[1]) & (before < FIRST_TOUCH[0])
            lifted = lap.throttle[near] < driving.FLAT
            rows.append({"Session": session["Date"], "Kind": "Quickest" if lap is session["Laps"][0] else "Other",
                         "ThrottleOff": before[near][lifted.argmax()] if lifted.any() else np.nan,
                         "FirstBrakePeak": 100 * lap.brake[near].max(),
                         "FullThrottle": driving.measure(lap, corner)["FullThrottle"]})
    return pd.DataFrame(rows).groupby(["Session", "Kind"], sort=False).median()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--laps", type=Path, help="folder of lap CSV files exported from Garage 61")
    source.add_argument("--track", help="track name, to fetch laps from the Garage 61 API")
    source.add_argument("--made-up", type=Path, help="write a labelled preview from made-up laps to this folder")
    parser.add_argument("--car", help="car name, needed with --track")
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
    made_up = bool(args.made_up)
    if args.track:
        sessions = garage61.fetch(args.track, args.car)
    else:
        files = made_up_files(results) if made_up else {p: lap_time(p) for p in sorted(args.laps.glob("*.csv"))}
        sessions = [{"Date": "One session", "Files": files, "Fuel": {}, "TrackTemp": np.nan}]
    for session in sessions:
        session["Laps"] = sorted(driving.load_all(session["Files"]), key=lambda lap: lap.seconds)
    if args.track:
        dates = pd.Series([pd.Timestamp(s["Date"]).strftime("%-d %b %Y") for s in sessions])
        count = dates.groupby(dates).cumcount() + 1
        for s, date, n in zip(sessions, dates, count):
            s["Date"] = f"{date}, no. {n}" if (dates == date).sum() > 1 else date
    sessions.sort(key=lambda session: -len(session["Laps"]))  # the corners are found in the fullest session

    laps = sessions[0]["Laps"]
    places = driving.corners(laps)
    table = measure_sessions(sessions, places)
    names = [n.strip() for n in args.names.split(",")] if args.names else [f"Corner {n}" for n in places["Corner"]]
    if len(names) != len(places):
        parser.error(f"found {len(places)} corners, but --names lists {len(names)}")
    about = pd.DataFrame([{
        "Session": s["Date"], "Laps": len(s["Laps"]), "Quickest": s["Laps"][0].seconds,
        "AverageGap": np.mean([lap.seconds for lap in s["Laps"][1:]]) - s["Laps"][0].seconds,
        "TrackTemp": s["TrackTemp"], "FuelQuickest": s["Fuel"].get(s["Laps"][0].path, np.nan),
        "FuelOthers": np.mean([s["Fuel"].get(lap.path, np.nan) for lap in s["Laps"][1:]])} for s in sessions])
    about.round(3).to_csv(results / "sessions.csv", index=False)
    corners, habits = driving.summary(table), driving.habits(table)
    corners.round(3).to_csv(results / "corners.csv", index=False)
    habits.round(4).to_csv(results / "habits.csv", index=False)
    causes, traces = explain(sessions, places, results)
    if causes is not None:
        plot_causes(causes, names, f"{title}: what the time was lost to", assets / "driving-style-causes.png", made_up)
    plot_overview(laps, places, table, names, title, assets / "driving-style.png", made_up)
    lost = table[table["Gap"] > 0].groupby("Corner")["Lost"].mean()
    worst = int(lost.to_numpy().argmax())
    corner = places.iloc[worst]
    if names[worst] == "Acque Minerali":
        approach(sessions, corner).round(1).to_csv(results / "acque-minerali.csv")
    started = table.loc[(table["Corner"] == corner["Corner"]) & (table["Session"] == sessions[0]["Date"]), "BrakePoint"]
    plot_corner(laps, traces, corner, started.max(), f"{title}: {names[worst]}, where most time is lost",
                assets / "driving-style-corner.png", made_up)
    print(about.round(2).to_string(index=False), lost.round(3).to_string(), corners.round(2).to_string(index=False),
          habits[(habits["Low"] * habits["High"]) > 0].round(3).to_string(index=False), sep="\n")


if __name__ == "__main__":
    main()
