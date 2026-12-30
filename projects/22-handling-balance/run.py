"""Measure understeer, oversteer and grip use through each corner, from iRacing laps.

Writes tables to results/ and the figures to docs/assets/.

Usage: python run.py [--track "Dino Ferrari Grand Prix"] [--car "911 Cup (992.2)"]
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab import balance, driving, garage61

HERE = Path(__file__).parent
ASSETS = HERE.parents[1] / "docs" / "assets"
NAVY, PURPLE, WHITE, ACCENT, GRID, GREY = "#1b1446", "#4a2c9b", "#ffffff", "#ed2024", "#e2ddf0", "#8a84a0"
CORNERS = ["Tamburello", "Villeneuve", "Tosa", "Piratella", "Acque Minerali", "Variante Alta", "Rivazza 1", "Rivazza 2"]
SHOWN = balance.PHASES[:3]
COLOURS = dict(zip(balance.PHASES, (ACCENT, GREY, PURPLE, NAVY)))
BANDS = np.array([80, 120, 150, 180, 220, 270]) / 3.6
EXAMPLE = "Piratella"
MISREAD = 0.10  # how wrong the gentle steering could be in the check
DRAWS = 5000
MIXED = (100, 180)  # km/h, where the car both brakes and corners hard
DIRECTIONS = ["Braking", "Mostly braking", "Half and half", "Mostly cornering", "Cornering"]


def style(ax, axis: str = "both") -> None:
    ax.set_facecolor(WHITE)
    ax.grid(axis=axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=NAVY)


def read(sessions: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Every sample of every lap, and where the corners are."""
    laps = driving.load_all({f: s for session in sessions for f, s in session["Files"].items()})
    places = driving.corners(laps)
    known = {lap.path: lap for lap in laps}
    tables = []
    for number, session in enumerate(sessions, 1):
        for file, seconds in session["Files"].items():
            if file not in known:
                continue
            distance = known[file].distance
            tables.append(balance.prepare(file, seconds).assign(
                Session=number, Date=session["Date"], Lap=file.stem, Seconds=seconds, Fuel=session["Fuel"][file],
                Distance=distance, Corner=np.searchsorted(places["End"].to_numpy()[:-1], distance) + 1))
    return pd.concat(tables, ignore_index=True), places


def by_phase(turning: pd.DataFrame, value: str) -> pd.DataFrame:
    """The middle value for each corner and phase of a session, one row per session and corner."""
    table = turning[turning["Phase"].isin(SHOWN)].groupby(["Corner", "Session", "Phase"])[value].median()
    return table.unstack()[SHOWN]


def pace_link(turning: pd.DataFrame) -> tuple[float, float, float]:
    """Seconds a lap for each 0.01 more grip used in corners, allowing for session and fuel, with a 95% range."""
    laps = turning.groupby("Lap").agg(Grip=("Grip", "mean"), Seconds=("Seconds", "first"), Fuel=("Fuel", "first"),
                                      Session=("Session", "first"))

    def slope(t: pd.DataFrame) -> float:
        x = np.column_stack([t["Grip"] * 100, t["Fuel"], pd.get_dummies(t["Session"]).to_numpy(float)])
        return np.linalg.lstsq(x, t["Seconds"], rcond=None)[0][0]

    rng = np.random.default_rng(1)
    groups = [g for _, g in laps.groupby("Session")]
    draws = [slope(pd.concat([g.iloc[rng.integers(0, len(g), len(g))] for g in groups])) for _ in range(DRAWS)]
    return slope(laps), *np.percentile(draws, [2.5, 97.5])


def by_direction(samples: pd.DataFrame) -> pd.DataFrame:
    """Grip regularly reached when braking, cornering, or mixing the two in different amounts."""
    slowing = samples[samples["OnTrack"] & (samples["Ahead"] < -0.2) & (samples["Speed"] * 3.6).between(*MIXED)]
    angle = np.degrees(np.arctan2(-slowing["Ahead"], slowing["Side"].abs()))
    band = pd.cut(angle, [0, 18, 36, 54, 72, 90], labels=DIRECTIONS[::-1])
    grip = slowing.groupby(band, observed=True)["Grip"]
    return pd.DataFrame({"Grip": grip.quantile(0.95), "Samples": grip.size()}).loc[DIRECTIONS]


def plot_corners(table: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9.5, 6.4), layout="constrained", facecolor=WHITE)
    style(ax, "x")
    ax.axvline(0, color=NAVY, lw=1.4)
    average = table.groupby("Corner").mean()
    for i, (corner, row) in enumerate(average.iterrows()):
        for j, phase in enumerate(SHOWN):
            y = i + 0.25 * (j - 1)
            ax.plot([0, row[phase]], [y, y], color=COLOURS[phase], lw=5, solid_capstyle="butt")
            ax.scatter(table.loc[corner, phase], [y] * table.loc[corner].shape[0], s=26, color=COLOURS[phase],
                       edgecolor=NAVY, linewidth=0.7, zorder=3)
    ax.set_yticks(range(len(average)), [f"{c} {CORNERS[c - 1]}" for c in average.index])
    ax.invert_yaxis()
    ax.set_xlabel("Extra steering against a gentle drive, degrees at the wheel (bar: average, dots: each session)",
                  color=NAVY)
    ax.text(0.005, 1.01, "◀ less steering: the rear is slipping more", transform=ax.transAxes, color=NAVY)
    ax.text(0.995, 1.01, "more steering: the front is slipping more ▶", transform=ax.transAxes, color=NAVY, ha="right")
    names = {"Braking": "On the brakes", "Off the pedals": "Off the pedals", "Part throttle": "Feeding in the throttle"}
    fig.legend(handles=[plt.Line2D([], [], color=COLOURS[p], lw=6, label=names[p]) for p in SHOWN],
               loc="outside upper left", ncols=3, frameon=False, labelcolor=NAVY)
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def plot_example(samples: pd.DataFrame, places: pd.DataFrame, slope: float, straight: float, path: Path) -> None:
    """The wheel through one corner on the quickest lap, against what the bend needs."""
    number = CORNERS.index(EXAMPLE) + 1
    place = places.iloc[number - 1]
    lap = samples[(samples["Lap"] == samples.loc[samples["Seconds"].idxmin(), "Lap"])
                  & samples["Distance"].between(place["Slowest"] - 130, place["Slowest"] + 130)]
    x, way = lap["Distance"] - place["Slowest"], lap.loc[lap["Side"].abs().idxmax(), "Way"]
    turned = np.degrees(lap["Wheel"] - straight) * way
    needed = np.degrees(slope * lap["Bend"]) * way
    fig, axes = plt.subplots(3, 1, figsize=(9.5, 7.6), sharex=True, layout="constrained", facecolor=WHITE,
                             height_ratios=[2.2, 1, 1])
    for ax in axes:
        style(ax)
    top, pedals, grip = axes
    top.plot(x, needed, color=NAVY, lw=2, ls="--", label="What the bend needs, driven gently")
    top.plot(x, turned, color=PURPLE, lw=2.6, label="Where the wheel was")
    top.fill_between(x, needed, turned, where=turned >= needed, color=PURPLE, alpha=0.25, interpolate=True, lw=0,
                     label="Extra: front slipping more")
    top.fill_between(x, needed, turned, where=turned < needed, color=ACCENT, alpha=0.45, interpolate=True, lw=0,
                     label="Less: rear slipping more")
    top.set_title("Steering wheel, degrees", loc="left", color=NAVY, fontsize=11)
    pedals.plot(x, 100 * lap["Throttle"], color=PURPLE, lw=2, label="Throttle")
    pedals.plot(x, 100 * lap["Brake"], color=ACCENT, lw=2, label="Brake")
    pedals.set_title("Pedals, percent", loc="left", color=NAVY, fontsize=11)
    grip.plot(x, lap["Side"].abs(), color=NAVY, lw=2, label="Cornering")
    grip.plot(x, lap["Ahead"], color=GREY, lw=2, label="Speeding up or slowing")
    grip.set_title("Force, g", loc="left", color=NAVY, fontsize=11)
    grip.set_xlabel(f"Metres from the slowest point of {EXAMPLE}", color=NAVY)
    grip.set_xlim(x.min(), x.max())
    for ax in axes:
        ax.legend(frameon=False, labelcolor=NAVY, loc="upper left" if ax is top else "center left",
                  bbox_to_anchor=None if ax is top else (1, 0.5), fontsize=9.5)
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def plot_grip(samples: pd.DataFrame, path: Path) -> None:
    """Every sample as a point of sideways and lengthways force."""
    fig, ax = plt.subplots(figsize=(7.6, 6.6), layout="constrained", facecolor=WHITE)
    style(ax)
    shown = samples[samples["OnTrack"]].iloc[::3]
    ax.scatter(shown["Side"], shown["Ahead"], s=3, color=GRID, lw=0)
    for phase in balance.PHASES:
        rows = shown[shown["Phase"] == phase]
        ax.scatter(rows["Side"], rows["Ahead"], s=3, color=COLOURS[phase], lw=0, alpha=0.5)
    angle = np.linspace(0, 2 * np.pi, 200)
    for g in (1, 2):
        ax.plot(g * np.cos(angle), g * np.sin(angle), color=NAVY, lw=1, ls=":")
        ax.text(0, -g - 0.02, f"{g} g", color=NAVY, fontsize=11, fontweight="bold", ha="center", va="top")
    ax.set_aspect("equal")
    ax.set_xlim(-2.4, 2.4)
    ax.set_ylim(-2.2, 1.3)
    ax.set_xlabel("Turning right          Sideways force, g          Turning left", color=NAVY)
    ax.set_ylabel("Slowing          Lengthways force, g          Speeding up", color=NAVY)
    handles = [plt.Line2D([], [], marker="o", ls="", ms=8, color=COLOURS[p], label=p) for p in balance.PHASES]
    fig.legend(handles=handles, loc="outside upper left", ncols=4, frameon=False, labelcolor=NAVY)
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--track", default="Dino Ferrari Grand Prix")
    parser.add_argument("--car", default="911 Cup (992.2)")
    args = parser.parse_args()
    samples, places = read(garage61.fetch(args.track, args.car))
    groups = [g for _, g in samples.groupby("Lap")]
    slope, straight = balance.gentle_steering(groups)
    samples["Extra"] = balance.extra_steering(samples, slope, straight)
    turning = samples[(samples["Phase"] != "") & samples["OnTrack"]].copy()
    turning["Limit"] = np.append(balance.limit(samples[samples["OnTrack"]], BANDS), np.nan)[
        (np.digitize(turning["Speed"], BANDS) - 1).clip(-1, len(BANDS) - 1)]
    turning["Used"] = 100 * turning["Grip"] / turning["Limit"]
    extra = by_phase(turning, "Extra")
    results = HERE / "results"
    results.mkdir(exist_ok=True)
    extra.round(1).to_csv(results / "extra-steering.csv")
    phases = turning.groupby("Phase").agg(
        ShareOfCornering=("Speed", lambda v: 100 * len(v) / len(turning)), Grip=("Grip", "median"),
        Used=("Used", "median"), Sideslip=("Sideslip", "median")).loc[balance.PHASES]
    phases.round(2).to_csv(results / "phases.csv")
    limits = pd.DataFrame({"FromKmh": 3.6 * BANDS[:-1], "ToKmh": 3.6 * BANDS[1:],
                           "Grip": balance.limit(samples[samples["OnTrack"]], BANDS)})
    limits.round(2).to_csv(results / "limits.csv", index=False)

    direction = by_direction(samples)
    direction.round(2).to_csv(results / "directions.csv", index_label="Direction")

    ASSETS.mkdir(parents=True, exist_ok=True)
    plot_corners(extra, ASSETS / "handling-balance.png")
    plot_example(samples, places, slope, straight, ASSETS / "handling-balance-corner.png")
    plot_grip(samples, ASSETS / "handling-balance-grip.png")

    print(f"{len(groups)} laps. Gentle steering {slope:.1f} rad per 1/m, straight at {np.degrees(straight):.2f} degrees")
    print(extra.groupby("Corner").mean().round(1).to_string())
    print("Corners and sessions with less steering on the brakes:", int((extra["Braking"] < 0).sum()), "of", len(extra))
    print(phases.round(2).to_string(), limits.round(2).to_string(index=False), sep="\n")
    print(direction.round(2).to_string())
    for wrong in (1 - MISREAD, 1 + MISREAD):
        turning["Checked"] = balance.extra_steering(turning, slope * wrong, straight)
        other = by_phase(turning, "Checked")
        print(f"If the gentle steering were {wrong:.0%}:", int((other["Braking"] < 0).sum()), "of", len(other),
              "negative; throttle above braking in", int((other["Part throttle"] > other["Braking"]).sum()))
        print(other.groupby("Corner").mean().round(1).T.to_string())
    noise = samples[(samples["Side"].abs() < 0.05)]["Sideslip"].abs().median()
    print("Sideslip noise on straights, degrees:", round(noise, 2))
    print("Seconds a lap for 0.01 more grip in corners: %.3f (%.3f to %.3f)" % pace_link(turning))


if __name__ == "__main__":
    main()
