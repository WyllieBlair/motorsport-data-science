"""Fit each race and write the tables and figure to results/.

Usage: python run.py [--races 2024:Sakhir 2024:Catalunya 2024:Hungaroring]
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from racelab.openf1 import race_laps
from racelab.tyres import clean_laps, degradation, fit, validate

DEFAULT_RACES = ["2024:Sakhir", "2024:Catalunya", "2024:Hungaroring"]
HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "tyre-degradation.png"
INK, MUTED, TEAL, PAPER = "#001f27", "#4a636b", "#025f73", "#f8f8ff"


def plot(table: pd.DataFrame, path: Path) -> None:
    races = list(table["Race"].unique())
    counts = [int((table["Race"] == r).sum()) for r in races]
    fig, axes = plt.subplots(
        len(races), 1, sharex=True, figsize=(8, 1.1 + 0.62 * sum(counts)),
        gridspec_kw={"height_ratios": counts}, squeeze=False, layout="constrained",
        subplot_kw={"facecolor": PAPER},
    )
    for ax, race in zip(axes[:, 0], races):
        rows = table[table["Race"] == race].iloc[::-1].reset_index(drop=True)
        ax.hlines(rows.index, rows["Low"], rows["High"], color=TEAL, lw=2)
        ax.scatter(rows["SecPerLap"], rows.index, s=70, color=TEAL, zorder=3)
        for i, row in rows.iterrows():
            ax.annotate(f"{row['SecPerLap']:.3f}", (row["SecPerLap"], i), xytext=(0, 8),
                        textcoords="offset points", ha="center", fontsize=10, color=INK)
        ax.axvline(0, color=MUTED, lw=1)
        ax.set_yticks(rows.index, rows["Compound"].str.title(), color=INK)
        ax.set_ylim(-0.5, len(rows) - 0.3)
        ax.set_title(race, loc="left", fontsize=11, fontweight="bold", color=INK)
        ax.grid(axis="x", color="#d3e0e5", lw=0.8)
        ax.set_axisbelow(True)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, colors=INK)
    axes[-1, 0].set_xlabel("Seconds lost per lap of tyre age (bars show 95% intervals)", color=MUTED)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--races", nargs="+", default=DEFAULT_RACES, metavar="YEAR:CIRCUIT")
    args = parser.parse_args()

    tables, scores = [], []
    for name in args.races:
        year, circuit = name.split(":", 1)
        race, raw = f"{year} {circuit}", race_laps(int(year), circuit)
        clean = clean_laps(raw)
        result = fit(clean)
        table = degradation(result, clean)
        table.insert(0, "Race", race)
        tables.append(table)

        errors = validate(clean)
        names = ["Model", "Shared trend", "No change"]
        scores.append({
            "Race": race, "RawLaps": len(raw), "CleanLaps": len(clean),
            "PredictedLaps": len(errors),
            "LapNumberEffect": result.params["LapNumber"],
            "TrafficEffect": result.params["Traffic"],
            **{f"MAE {n}": errors[n].abs().mean() for n in names},
        })

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    table, scores = pd.concat(tables, ignore_index=True), pd.DataFrame(scores)
    table.round(4).to_csv(results / "degradation.csv", index=False)
    scores.round(4).to_csv(results / "validation.csv", index=False)
    SITE_FIGURE.parent.mkdir(parents=True, exist_ok=True)
    plot(table, SITE_FIGURE)
    print(table.round(4).to_string(index=False), scores.round(4).T.to_string(), sep="\n\n")


if __name__ == "__main__":
    main()
