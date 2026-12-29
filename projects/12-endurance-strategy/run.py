"""Compare ways of planning a 24-hour race, and write the tables and figure.

Usage: python run.py [--runs 1000] [--workers 4]
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.endurance import (GREEN, OPEN, Race, draw_cautions, fixed_rule, longest_drive, optimal,
                               simulate, solve)

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "endurance-strategy.png"
INK, MUTED, TEAL, SUNSET = "#001F27", "#5a636d", "#025F73", "#F2A61A"

# Rolex 24 at Daytona: cautions, laps under caution and laps completed by the winner.
# Source: racing-reference.info race results pages. 2025 and 2026 list no caution totals.
ROLEX = pd.DataFrame(
    {"Cautions": [17, 15, 15], "CautionLaps": [120, 87, 89], "Laps": [761, 783, 791]},
    index=[2022, 2023, 2024],
)
GREEN_LAP = 97  # seconds, assumed for a GTP car: 31 laps is the reported stint of about 50 minutes
DRIVE_LIMIT = 4  # hours in any six
IGNORE = 2.0  # a caution share that is never reached
SHARES = np.round(np.arange(0.1, 1.0, 0.1), 1)


def rate(years: pd.DataFrame) -> float:
    return years["Cautions"].sum() / (years["Laps"] - years["CautionLaps"]).sum()


BASE = Race(
    laps=round(ROLEX["Laps"].mean()),
    stint_laps=31,
    tyre_sets=20,  # 21 allowed for qualifying and the race
    max_tyre_age=93,
    caution_rate=rate(ROLEX),
    caution_laps=ROLEX["CautionLaps"].sum() / ROLEX["Cautions"].sum(),
    refuel=40,
    # Not published, so assumed. Each is varied below.
    tyre_change=20,
    pit_lane=30,
    caution_stop=15,
    closed_penalty=30,
    wear=0.04,
)
VARIED = {
    "Seconds lost by a caution stop": ("caution_stop", 5, 30),
    "Seconds lost in the pit lane": ("pit_lane", 20, 45),
    "Tyre wear, seconds per lap": ("wear", 0.02, 0.08),
    "Seconds to change tyres": ("tyre_change", 12, 30),
    "Caution rate, against 2022 to 2024": ("caution_rate", BASE.caution_rate / 2, BASE.caution_rate * 1.5),
    "Tyre sets": ("tyre_sets", 16, 25),
}


def compare(race: Race, runs: int, seed: int) -> tuple[pd.DataFrame, dict]:
    """Average loss of each way of deciding, over the same simulated races."""
    track = draw_cautions(race, runs, seed)
    _, policy = solve(race)
    results = {"Best policy": simulate(race, track, optimal(policy))}
    for share in [*SHARES, IGNORE]:
        name = "Ignore cautions" if share == IGNORE else f"Caution stop from {share:.0%} used"
        results[name] = simulate(race, track, fixed_rule(race, share))
    ignore = results["Ignore cautions"]["loss"]
    rows = []
    for name, result in results.items():
        saved = ignore - result["loss"]
        rows.append({
            "Plan": name,
            "SecondsSaved": saved.mean(),
            "Margin95": 1.96 * saved.std(ddof=1) / np.sqrt(runs),
            "BetterThanIgnoring": (saved > 0).mean(),
            "Stops": result["stops"].sum(axis=1).mean(),
            "CautionStops": (result["stops"] & (track == OPEN)).sum(axis=1).mean(),
        })
    return pd.DataFrame(rows), {"track": track, **results}


def vary(job: tuple[str, str, float, int]) -> dict:
    """Repeat the comparison with one assumption changed."""
    label, field, value, runs = job
    varied, _ = compare(replace(BASE, **{field: value}), runs, seed=1)
    rules = varied[varied["Plan"].str.startswith("Caution stop")]
    top = rules["SecondsSaved"].to_numpy().argmax()
    return {"Assumption": label, "Value": value, "BestShare": SHARES[top],
            "RuleSaves": rules["SecondsSaved"].iloc[top],
            "BestPolicySaves": varied["SecondsSaved"].iloc[0],
            "RuleAt30Saves": rules["SecondsSaved"].iloc[2]}


def drivers(track: np.ndarray, stops: np.ndarray) -> pd.DataFrame:
    """How often a fixed driver rota breaks the limit of four hours in any six."""
    # Caution laps take whatever time is left of the 24 hours, on average.
    slow = (24 * 3600 - GREEN_LAP * (track == GREEN).sum(axis=1).mean()) / (track != GREEN).sum(axis=1).mean()
    seconds = np.where(track == GREEN, GREEN_LAP, slow)
    rows = []
    for crew in (3, 4):
        for stints in (1, 2, 3, 4, 5):
            hours = longest_drive(stops, seconds, stints, crew)
            rows.append({"Drivers": crew, "StintsPerTurn": stints, "TypicalHours": np.median(hours),
                         "WorstHours": hours.max(), "BreaksLimit": (hours > DRIVE_LIMIT).mean()})
    return pd.DataFrame(rows)


def plot(table: pd.DataFrame, path: Path) -> None:
    rules = table[table["Plan"].str.startswith("Caution stop")]
    best = table.set_index("Plan").loc["Best policy", "SecondsSaved"]
    top = int(rules["SecondsSaved"].to_numpy().argmax())
    fig, ax = plt.subplots(figsize=(8, 4.6), layout="constrained")
    colours = [SUNSET if i == top else TEAL for i in range(len(rules))]
    bars = ax.bar([f"{s:.0%}" for s in SHARES], rules["SecondsSaved"], color=colours, width=0.72)
    for i, label in enumerate(ax.bar_label(bars, fmt="%.0f", padding=-16, fontsize=11, fontweight="bold")):
        label.set_color(INK if i == top else "white")
    ax.axhline(best, color=INK, lw=1.5, ls=(0, (4, 3)))
    ax.annotate(f"Best possible policy: {best:.0f}", (len(rules) - 0.6, best), xytext=(0, 5),
                textcoords="offset points", ha="right", color=INK, fontsize=10)
    ax.set_ylim(min(0, rules["SecondsSaved"].min() * 1.1), best * 1.14)
    ax.set_xlabel("Stop under caution once this much of the tank is used", color=MUTED)
    ax.set_ylabel("Seconds saved over 24 hours", color=MUTED)
    ax.spines[:].set_visible(False)
    ax.grid(axis="y", color="#e3e7ea", lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, colors=INK)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=4, help="each needs about 1 GB of memory")
    args = parser.parse_args()

    table, raw = compare(BASE, args.runs, seed=1)
    rota = drivers(raw["track"], raw["Best policy"]["stops"])

    jobs = [(label, field, value, args.runs)
            for label, (field, *values) in VARIED.items() for value in values]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(vary, jobs))
    sensitivity = pd.DataFrame(rows)

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    for name, frame in {"plans": table, "sensitivity": sensitivity, "drivers": rota}.items():
        frame.round(4).to_csv(results / f"{name}.csv", index=False)
        print(frame.round(3).to_string(index=False), end="\n\n")
    SITE_FIGURE.parent.mkdir(parents=True, exist_ok=True)
    plot(table, SITE_FIGURE)


if __name__ == "__main__":
    main()
