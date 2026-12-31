"""Compare teammates' qualifying laps across three seasons, and find where the time is.

Writes tables to results/ and the figures to docs/assets/.

Usage: python run.py [--years 2023 2024 2025] [--example Monza 2024]
"""

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.error import HTTPError

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # each session already has its own process

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.collections import LineCollection

from racelab import habits, openf1
from racelab import telemetry as tm

MAX_GAP = 0.02  # teammates further apart than this were not both on a clean lap
SIMULATED = 5  # simulated feeds per pair, for the size of the errors
DRAWS = 5000

HERE = Path(__file__).parent
ASSETS = HERE.parents[1] / "docs" / "assets"
NAVY, PURPLE, WHITE, ACCENT, GRID = "#1b1446", "#4a2c9b", "#ffffff", "#ed2024", "#e2ddf0"


def session_report(year: int, circuit: str) -> tuple[dict, list[dict]]:
    session, rows = tm.load_session(year, circuit, every=True)
    if session is None:
        return {"Year": year, "Circuit": circuit, "Excluded": "wet, or too few laps recorded"}, []
    rng = np.random.default_rng(0)
    speed, pedals = tm.speed_zones(session.traces), tm.pedal_zones(session.traces)
    out = []
    for row in rows:
        i, j = row.pop("i"), row.pop("j")
        row = {"Year": year} | row
        if i is None or j is None or row["Gap"] > MAX_GAP * row["LapTime"]:
            continue
        gains = tm.zone_gains(session.traces[i], session.traces[j], speed)
        assert abs(gains["Gain"].sum() - row["Gap"]) < 0.002
        row |= {f"Gain {z}": gains["Gain"].get(z, 0.0) for z in tm.ZONES}
        row |= {f"Seconds {z}": gains["Seconds"].get(z, 0.0) for z in tm.ZONES}
        for name, zone in (("speed", speed), ("pedals", pedals)):
            error = tm.split_error(session, i, j, zone, SIMULATED, rng)
            row[f"Error {name}"] = float((error**2).mean() ** 0.5)
        out.append(row)
    summary = {"Year": year, "Circuit": circuit, "Laps": len(session.laps), "Length": session.reference.length,
               "ClockSpread": session.clock.std(), "ClockMax": np.abs(session.clock).max(),
               "Check1": np.sqrt((session.check[:, 0] ** 2).mean()),
               "Check2": np.sqrt((session.check[:, 1] ** 2).mean())}
    return summary, out


def shares(table: pd.DataFrame) -> pd.DataFrame:
    """Each zone's share of the total gap and of lap time, with 95% intervals over race weekends."""
    gain = table.groupby(["Year", "Circuit"])[[f"Gain {z}" for z in tm.ZONES]].sum().to_numpy()
    spent = table[[f"Seconds {z}" for z in tm.ZONES]].sum().to_numpy()
    rng = np.random.default_rng(0)
    drawn = gain[rng.integers(len(gain), size=(DRAWS, len(gain)))].sum(axis=1)
    drawn = 100 * drawn / drawn.sum(axis=1, keepdims=True)
    low, high = np.percentile(drawn, [2.5, 97.5], axis=0)
    return pd.DataFrame({"Zone": tm.ZONES, "ShareOfGap": 100 * gain.sum(axis=0) / gain.sum(),
                         "Low": low, "High": high, "ShareOfLap": 100 * spent / spent.sum()})


def style(ax, axis: str = "y") -> None:
    ax.set_facecolor(WHITE)
    ax.grid(axis=axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=NAVY)


def plot_example(session: tm.Session, row: dict, circuit: str, year: int, path: Path,
                 narrow: bool = False) -> None:
    a, b = session.traces[row["i"]], session.traces[row["j"]]
    km, gap = session.grid / 1000, b.time - a.time
    fig = plt.figure(figsize=(10, 9.5 if narrow else 7), layout="constrained", facecolor=WHITE)
    if narrow:  # one above another, for phones
        top, low, side = (fig.add_subplot(part) for part in fig.add_gridspec(3, 1, height_ratios=[1, 1, 1.2]))
    else:
        grid = fig.add_gridspec(2, 2, width_ratios=[1.7, 1], height_ratios=[1.25, 1])
        top, low, side = fig.add_subplot(grid[0, 0]), fig.add_subplot(grid[1, 0]), fig.add_subplot(grid[:, 1])
    for ax in (top, low):
        style(ax)
        ax.set_xlim(0, km[-1])
        for line in session.lines[1:3] - session.lines[0]:
            ax.axvline(line / 1000, color=NAVY, lw=0.8, ls=":")
    top.plot(km, a.speed * 3.6, color=PURPLE, lw=2, label=a.driver)
    top.plot(km, b.speed * 3.6, color=ACCENT, lw=1.6, label=b.driver)
    top.set_ylabel("Speed, km/h", color=NAVY)
    top.tick_params(labelbottom=False)
    top.legend(frameon=False, labelcolor=NAVY, ncols=2, loc="lower right")
    low.axhline(0, color=NAVY, lw=1)
    low.fill_between(km, gap, 0, where=gap >= 0, color=PURPLE, alpha=0.35, lw=0, interpolate=True)
    low.fill_between(km, gap, 0, where=gap <= 0, color=ACCENT, alpha=0.5, lw=0, interpolate=True)
    low.plot(km, gap, color=NAVY, lw=1.6)
    low.set_ylabel(f"{a.driver} ahead by, seconds", color=NAVY)
    low.set_xlabel("Distance round the lap, km. Dotted lines mark the sectors.", color=NAVY)

    # Gain per 100 m, so the colours show where on the circuit it was made.
    points = np.array([np.interp((session.grid + session.lines[0]) % session.reference.length,
                                 session.reference.s, c) for c in session.reference.points.T[:2]]).T
    width = max(int(100 / np.diff(session.grid)[0]), 1)
    rate = np.convolve(np.diff(gap), np.ones(width), mode="same")
    lines = LineCollection(np.stack([points[:-1], points[1:]], axis=1), array=rate, lw=6, capstyle="round",
                           cmap=matplotlib.colors.LinearSegmentedColormap.from_list(
                               "gain", [ACCENT, "#D5DADF", PURPLE]))
    limit = np.percentile(np.abs(rate), 98)
    lines.set_clim(-limit, limit)
    side.add_collection(lines)
    side.plot(*points[0], "o", color=NAVY, ms=7)
    side.annotate("Start", points[0], xytext=(8, 6), textcoords="offset points", color=NAVY)
    side.set_aspect("equal")
    side.autoscale_view()
    side.axis("off")
    bar = fig.colorbar(lines, ax=side, orientation="horizontal", shrink=0.8, ticks=[-limit, 0, limit])
    bar.ax.set_xticklabels([f"{b.driver} gains", "level", f"{a.driver} gains"], color=NAVY)
    bar.outline.set_visible(False)
    bar.ax.tick_params(length=0)
    fig.suptitle(f"{circuit} {year}, {row['Segment']}: {a.driver} beat {b.driver} by {row['Gap']:.3f} s",
                 color=NAVY, fontweight="bold", x=0.01, ha="left")
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def plot_shares(table: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 4), layout="constrained", facecolor=WHITE)
    style(ax, "x")
    y = np.arange(len(table))[::-1]
    ax.barh(y + 0.19, table["ShareOfGap"], height=0.34, color=PURPLE, label="Share of the gap between teammates")
    ax.barh(y - 0.19, table["ShareOfLap"], height=0.34, color=ACCENT, label="Share of lap time")
    ax.hlines(y + 0.19, table["Low"], table["High"], color=NAVY, lw=1.5)
    for at, r in zip(y, table.itertuples()):
        ax.text(max(r.High, r.ShareOfGap) + 0.8, at + 0.19, f"{r.ShareOfGap:.0f}%", va="center", color=NAVY)
        ax.text(r.ShareOfLap + 0.8, at - 0.19, f"{r.ShareOfLap:.0f}%", va="center", color=NAVY)
    ax.set_yticks(y, table["Zone"])
    ax.axvline(0, color=NAVY, lw=1)
    ax.set_xlabel("Percent. Lines show 95% intervals.", color=NAVY)
    fig.legend(loc="outside upper left", ncols=2, frameon=False, labelcolor=NAVY)
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def plot_habits(split: pd.DataFrame, found: pd.DataFrame, path: Path) -> None:
    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 0.9 + 0.42 * max(len(found), 7)), layout="constrained",
                                      facecolor=WHITE, width_ratios=[1, 1.5])
    names = {"Habit": "Every weekend\n(habit)", "Weekend": "One weekend\n(circuit or set-up)", "One-off": "One lap only"}
    style(left, "x")
    y = np.arange(len(split))[::-1]
    left.barh(y, 100 * split["Share"], height=0.5, color=[PURPLE, ACCENT, "#8a84a0"])
    left.hlines(y, 100 * split["Low"], 100 * split["High"], color=NAVY, lw=1.5)
    for at, r in zip(y, split.itertuples()):
        left.text(100 * max(r.High, r.Share) + 2, at, f"{100 * r.Share:.0f}%", va="center", color=NAVY)
    left.set_yticks(y, split["Source"].map(names))
    left.set_xlim(right=100 * split["High"].max() + 14)
    left.axvline(0, color=NAVY, lw=1)
    left.set_title("What the differences between teammates are", loc="left", color=NAVY, fontsize=11)
    left.set_xlabel("Percent. Lines show 95% intervals.", color=NAVY)
    style(right, "x")
    y = np.arange(len(found))[::-1]
    right.hlines(y, found["Low"], found["High"], color=PURPLE, lw=2)
    right.scatter(found["Gain"], y, color=PURPLE, s=50, zorder=3)
    right.set_yticks(y, [f"{r.Driver} on {r.Teammate}, {r.Zone[0].lower() + r.Zone[1:]}" for r in found.itertuples()])
    right.set_ylim(-0.8, len(found) - 0.2)
    right.axvline(0, color=NAVY, lw=1)
    right.set_title("Strengths that held up across weekends", loc="left", color=NAVY, fontsize=11)
    right.set_xlabel("Seconds a lap gained there beyond the usual share of the gap", color=NAVY)
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--years", type=int, nargs="+", default=[2023, 2024, 2025])
    parser.add_argument("--example", nargs=2, default=["Monza", "2024"], metavar=("CIRCUIT", "YEAR"))
    args = parser.parse_args()

    weekends = [(year, circuit) for year in args.years
                for circuit in openf1.get("sessions", year=year, session_name="Qualifying")["circuit_short_name"]]
    missing = []
    for weekend in weekends:  # download one at a time, then use every core
        try:
            tm.fetch_session(*weekend, every=True)
        except HTTPError as error:
            if error.code != 404:
                raise
            missing.append(weekend)
    weekends = [w for w in weekends if w not in missing]
    with ProcessPoolExecutor() as pool:
        reports = list(pool.map(session_report, *zip(*weekends)))
    sessions = pd.DataFrame([s for s, _ in reports] + [{"Year": y, "Circuit": c, "Excluded": "no lap times in OpenF1"}
                                                       for y, c in missing])
    gaps = pd.DataFrame([row for _, rows in reports for row in rows])
    mates = gaps[gaps["Kind"] == "Teammates"]
    share = shares(mates)
    yearly = pd.concat([shares(g).assign(Year=year) for year, g in mates.groupby("Year")])
    profile = habits.profiles(mates, tm.ZONES)
    split = habits.sources(profile, tm.ZONES)
    pace = habits.sources(profile, ["Gap"])
    # Error speed is per band, so four of its squares belong to each comparison.
    measuring = len(tm.ZONES) * (mates["Error speed"] ** 2).mean() / (profile[tm.ZONES] ** 2).sum(axis=1).mean()
    strong = habits.strengths(profile, tm.ZONES)

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    sessions.round(4).to_csv(results / "sessions.csv", index=False)
    gaps.round(4).to_csv(results / "gaps.csv", index=False)
    pd.concat([share.assign(Year="All"), yearly]).round(2).to_csv(results / "shares.csv", index=False)
    pd.concat([split.assign(Of="Where time is gained"), pace.assign(Of="Whole gap")]).round(3).to_csv(
        results / "sources.csv", index=False)
    strong.round(4).to_csv(results / "strengths.csv", index=False)
    ASSETS.mkdir(parents=True, exist_ok=True)
    plot_shares(share, ASSETS / "qualifying-telemetry-season.png")
    plot_habits(split, strong[strong["Holds"]].sort_values("Gain", ascending=False), ASSETS / "qualifying-telemetry-habits.png")
    circuit, year = args.example[0], int(args.example[1])
    session, rows = tm.load_session(year, circuit)
    front = next(r for r in rows if r["Kind"] == "Front two")
    plot_example(session, front, circuit, year, ASSETS / "qualifying-telemetry.png")

    print(sessions.round(3).to_string(index=False))
    print(share.round(1).to_string(index=False))
    print(yearly.round(1).to_string(index=False))
    # The last part of qualifying both reached is when both try hardest.
    last = mates.sort_values("Segment").drop_duplicates(["Year", "Circuit", "Team"], keep="last")
    print("Last shared part only:", shares(last).round(1).to_string(index=False), sep="\n")
    print("Front two:", shares(gaps[gaps["Kind"] == "Front two"]).round(1).to_string(index=False), sep="\n")
    print("Where time is gained:", split.round(2).to_string(index=False), "Whole gap:", pace.round(2).to_string(index=False), sep="\n")
    print(f"Measuring error alone: {100 * measuring:.0f}% of where time is gained")
    print(strong.head(20).round(3).to_string(index=False), f"{len(strong)} looked at", sep="\n")
    used = sessions[sessions["Laps"].notna()]
    print(f"Sessions {len(used)}, laps {used['Laps'].sum():.0f}, comparisons {len(mates)}, "
          f"pairs {profile.groupby(['Driver', 'Teammate']).ngroups}")
    print("Sector line error, ms:", (1000 * np.sqrt((used[["Check1", "Check2"]] ** 2).mean())).round(1).to_dict())
    print("Error per zone, s:", (mates[["Error speed", "Error pedals"]] ** 2).mean().pow(0.5).round(3).to_dict(),
          "typical gap", mates["Gap"].median().round(3), mates["Gap"].mean().round(3))


if __name__ == "__main__":
    main()
