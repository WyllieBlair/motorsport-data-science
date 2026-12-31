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

from racelab.charts import BLUE, DARK, GREY, GRID, INK, PAPER
from racelab import balance, driving, garage61

HERE = Path(__file__).parent
ASSETS = HERE.parents[2] / "docs" / "assets"
CORNERS = ["Tamburello", "Villeneuve", "Tosa", "Piratella", "Acque Minerali", "Variante Alta", "Rivazza 1", "Rivazza 2"]
SHOWN = balance.PHASES[:3]
COLOURS = dict(zip(balance.PHASES, (BLUE, GREY, DARK, INK)))
BANDS = np.array([80, 120, 150, 180, 220, 270]) / 3.6
EXAMPLE = "Piratella"
MISREAD = 0.10  # how wrong the gentle steering could be in the check
DRAWS = 5000
MIXED = (100, 180)  # km/h, where the car both brakes and corners hard
DIRECTIONS = ["Braking", "Mostly braking", "Half and half", "Mostly cornering", "Cornering"]


def style(ax, axis: str = "both") -> None:
    ax.set_facecolor(PAPER)
    ax.grid(axis=axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)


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
    fig, ax = plt.subplots(figsize=(9.5, 6.4), layout="constrained", facecolor=PAPER)
    style(ax, "x")
    ax.axvline(0, color=INK, lw=1.4)
    average = table.groupby("Corner").mean()
    for i, (corner, row) in enumerate(average.iterrows()):
        for j, phase in enumerate(SHOWN):
            y = i + 0.25 * (j - 1)
            ax.plot([0, row[phase]], [y, y], color=COLOURS[phase], lw=5, solid_capstyle="butt")
            ax.scatter(table.loc[corner, phase], [y] * table.loc[corner].shape[0], s=26, color=COLOURS[phase],
                       edgecolor=INK, linewidth=0.7, zorder=3)
    ax.set_yticks(range(len(average)), [f"{c} {CORNERS[c - 1]}" for c in average.index])
    ax.invert_yaxis()
    ax.set_xlabel("Extra steering against a gentle drive, degrees at the wheel (bar: average, dots: each session)",
                  color=INK)
    ax.text(0.005, 1.01, "◀ less steering: the rear is slipping more", transform=ax.transAxes, color=INK)
    ax.text(0.995, 1.01, "more steering: the front is slipping more ▶", transform=ax.transAxes, color=INK, ha="right")
    names = {"Braking": "On the brakes", "Off the pedals": "Off the pedals", "Part throttle": "Feeding in the throttle"}
    fig.legend(handles=[plt.Line2D([], [], color=COLOURS[p], lw=6, label=names[p]) for p in SHOWN],
               loc="outside upper left", ncols=3, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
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
    fig, axes = plt.subplots(3, 1, figsize=(9.5, 7.6), sharex=True, layout="constrained", facecolor=PAPER,
                             height_ratios=[2.2, 1, 1.2])
    for ax in axes:
        style(ax)
    top, pedals, force = axes
    top.plot(x, needed, color=INK, lw=2, ls="--", label="Steering this bend needs, driven gently")
    top.plot(x, turned, color=DARK, lw=2.6, label="How far I turned the wheel")
    top.fill_between(x, needed, turned, where=turned < needed, color=BLUE, alpha=0.45, interpolate=True, lw=0,
                     label="Less than it needs: the rear is slipping")
    top.fill_between(x, needed, turned, where=turned >= needed, color=DARK, alpha=0.25, interpolate=True, lw=0,
                     label="More than it needs: the front is slipping")
    top.set_title("Steering wheel, degrees", loc="left", color=INK, fontsize=11)
    pedals.plot(x, 100 * lap["Throttle"], color=DARK, lw=2)
    pedals.plot(x, 100 * lap["Brake"], color=BLUE, lw=2)
    pedals.set_title("Pedals, percent", loc="left", color=INK, fontsize=11)
    pedals.set_ylim(-5, 128)
    pedals.set_yticks([0, 50, 100])
    pedals.text(-48, 62, "Brake", color=BLUE, fontweight="bold")
    pedals.text(80, 108, "Throttle", color=DARK, fontweight="bold")
    force.plot(x, lap["Side"].abs(), color=DARK, lw=2)
    force.plot(x, lap["Ahead"], color=BLUE, lw=2)
    force.axhline(0, color=INK, lw=0.8)
    force.set_title("Force, as a multiple of the car's weight", loc="left", color=INK, fontsize=11)
    force.text(0, 2.25, "Turning", color=DARK, fontweight="bold")
    force.text(-70, -1.15, "Slowing", color=BLUE, fontweight="bold")
    force.set_ylim(-1.8, 2.8)
    force.set_xlabel(f"Metres before (−) and after the slowest point of {EXAMPLE}", color=INK)
    force.set_xlim(x.min(), x.max())
    fig.legend(*top.get_legend_handles_labels(), loc="outside upper left", ncols=2, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def plot_grip(samples: pd.DataFrame, path: Path) -> None:
    """Every sample as a point of sideways and lengthways force."""
    fig, ax = plt.subplots(figsize=(7.6, 6.6), layout="constrained", facecolor=PAPER)
    fig.set_figheight(0.87 * fig.get_figwidth() + 0.9)  # the drawing is square, with its key above
    style(ax)
    ax.grid(visible=False)
    shown = samples[samples["OnTrack"]].iloc[::3]
    ax.scatter(shown["Side"], shown["Ahead"], s=3, color=GRID, lw=0)
    groups = {"Braking and turning": (["Braking"], BLUE), "Turning, off the pedals": (["Off the pedals"], GREY),
              "Turning, on the throttle": (["Part throttle", "Full throttle"], DARK)}
    for phases, colour in groups.values():
        rows = shown[shown["Phase"].isin(phases)]
        ax.scatter(rows["Side"], rows["Ahead"], s=3, color=colour, lw=0, alpha=0.5)
    angle = np.linspace(0, 2 * np.pi, 200)
    for g, words in ((1, "The car's own weight"), (2, "Twice its weight")):
        ax.plot(g * np.cos(angle), g * np.sin(angle), color=INK, lw=1.2, ls=":")
        ax.text(0, -g - 0.03, words, color=INK, fontsize=10, fontweight="bold", ha="center", va="top",
                bbox={"facecolor": PAPER, "alpha": 0.8, "lw": 0, "pad": 1})
    for x, y, words, side in ((0, 1.2, "Speeding up", "center"), (0, -2.55, "Slowing down", "center"),
                              (-2.5, 1.2, "Turning right", "left"), (2.5, 1.2, "Turning left", "right")):
        ax.text(x, y, words, color=INK, ha=side, va="center")
    ax.set_aspect("equal")
    ax.set_xlim(-2.5, 2.5)
    ax.set_ylim(-2.7, 1.35)
    ax.set_xticks([])
    ax.set_yticks([])
    handles = [plt.Line2D([], [], marker="o", ls="", ms=8, color=colour, label=name) for name, (_, colour) in groups.items()]
    fig.legend(handles=handles, loc="outside upper left", ncols=3, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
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
