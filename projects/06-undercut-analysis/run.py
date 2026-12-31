"""Measure every pit stop exchange, fit the undercut model and test it on later seasons.

Writes tables to results/ and the figures to docs/assets/.

Usage: python run.py
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab import openf1
from racelab.undercut import MAX_WAIT, exchanges, fit_model

FIT, TEST = (2023, 2024), (2025, 2026)
SWAPS = 5000  # resamples of whole races, for the intervals

HERE = Path(__file__).parent
ASSETS = HERE.parents[1] / "docs" / "assets"
NAVY, PURPLE, WHITE, ACCENT, GRID = "#1b1446", "#4a2c9b", "#ffffff", "#ed2024", "#e2ddf0"


def season(year: int) -> pd.DataFrame:
    sessions = openf1.get("sessions", year=year, session_name="Race")
    if "is_cancelled" in sessions:
        sessions = sessions[~sessions["is_cancelled"].eq(True)]
    tables = []
    for circuit in sessions["circuit_short_name"]:
        lane = openf1.pit_lane_times(year, circuit)
        if lane.empty:
            continue
        table = exchanges(openf1.race_laps(year, circuit), lane, openf1.penalties_served(year, circuit))
        tables.append(table.assign(Year=year, Circuit=circuit))
    return pd.concat(tables, ignore_index=True)


def race_interval(values: pd.DataFrame, races: pd.Series) -> tuple[float, float]:
    """95% interval for mean(first column - second), resampling whole races."""
    gap = (values.iloc[:, 0] - values.iloc[:, 1]).groupby(races.to_numpy()).agg(["sum", "size"]).to_numpy()
    picks = np.random.default_rng(0).integers(len(gap), size=(SWAPS, len(gap)))
    totals = gap[picks].sum(axis=1)
    return tuple(np.percentile(totals[:, 0] / totals[:, 1], [2.5, 97.5]))


def score(model, past: pd.DataFrame, table: pd.DataFrame) -> dict:
    """Errors in seconds for the gain, and Brier scores for whether the undercut worked."""
    race = table["Year"].astype(str) + table["Circuit"]
    overall = past["TyreGain"].mean()
    by_circuit = table["Circuit"].map(past.groupby("Circuit")["TyreGain"].mean()).fillna(overall)
    error = pd.DataFrame({
        "Circuit average": (table["TyreGain"] - by_circuit).abs(),
        "Model": (table["TyreGain"] - model.tyre_gain(table["Wait"])).abs(),
    })
    tries = table[table["Undercut"]]
    chance = model.chance(tries["Needed"].to_numpy(), tries["Wait"].to_numpy())
    brier = pd.DataFrame({
        "Past rate": (tries["Worked"] - past.loc[past["Undercut"], "Worked"].mean()) ** 2,
        "Model": (tries["Worked"] - chance) ** 2,
        "Before": (tries["Worked"] - model.chance(tries["Needed"].to_numpy())) ** 2,
        "NoPenalties": (tries["Worked"] - model.chance(tries["GapBefore"].to_numpy(), tries["Wait"].to_numpy())) ** 2,
    })
    low, high = race_interval(error, race)
    brier_low, brier_high = race_interval(brier[["Past rate", "Model"]], race[tries.index])
    before_low, before_high = race_interval(brier[["Past rate", "Before"]], race[tries.index])
    return {
        "Races": race.nunique(), "Exchanges": len(table), "OverallError": (table["TyreGain"] - overall).abs().mean(),
        "CircuitError": error["Circuit average"].mean(), "ModelError": error["Model"].mean(),
        "ErrorSavedLow": low, "ErrorSavedHigh": high,
        "Undercuts": len(tries), "Worked": tries["Worked"].mean(), "MeanChance": chance.mean(),
        "PastRateBrier": brier["Past rate"].mean(), "ModelBrier": brier["Model"].mean(),
        "BrierSavedLow": brier_low, "BrierSavedHigh": brier_high,
        "IgnoringPenaltiesBrier": brier["NoPenalties"].mean(), "BeforeAnswerBrier": brier["Before"].mean(),
        "BeforeSavedLow": before_low, "BeforeSavedHigh": before_high,
    }


def style(ax) -> None:
    ax.set_facecolor(WHITE)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=NAVY)


def plot_gain(table: pd.DataFrame, model, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 5), layout="constrained", facecolor=WHITE)
    style(ax)
    ax.axhline(0, color=NAVY, lw=1)
    jitter = np.random.default_rng(0).uniform(-0.16, 0.16, len(table))
    ax.scatter(table["Wait"] + jitter, table["TyreGain"], s=20, color=PURPLE, alpha=0.35, lw=0,
               label="One exchange")
    waits = np.arange(1, MAX_WAIT + 1)
    ax.plot(waits, model.tyre_gain(waits), color=ACCENT, lw=3, zorder=3, label="Model")
    for wait in waits:
        ax.annotate(f"{model.tyre_gain(wait):.1f} s", (wait, model.tyre_gain(wait)), xytext=(0, 14),
                    textcoords="offset points", ha="center", fontsize=11, fontweight="bold", color=NAVY,
                    bbox={"facecolor": WHITE, "edgecolor": "none", "pad": 1.5})
    ax.set_xticks(waits)
    ax.set_xlabel("Laps the rival waited before stopping", color=NAVY)
    ax.set_ylabel("Seconds gained by stopping first\n(with equal time in the pit lane)", color=NAVY)
    fig.legend(loc="outside upper left", ncols=2, frameon=False, labelcolor=NAVY)
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def plot_success(groups: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.2), layout="constrained", facecolor=WHITE)
    style(ax)
    x = np.arange(len(groups))
    ax.bar(x - 0.2, 100 * groups["Worked"], width=0.38, color=PURPLE, label="Worked")
    ax.bar(x + 0.2, 100 * groups["Chance"], width=0.38, color=ACCENT, label="Model's chance")
    for i, row in enumerate(groups.itertuples()):
        ax.text(i - 0.2, 100 * row.Worked + 1.5, f"{100 * row.Worked:.0f}%", ha="center", color=NAVY)
        ax.text(i + 0.2, 100 * row.Chance + 1.5, f"{100 * row.Chance:.0f}%", ha="center", color=NAVY)
    ax.set_xticks(x, [f"{g}\n{n} tries" for g, n in zip(groups.index, groups["Tries"])])
    ax.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.set_xlabel("Gap to the car ahead, one lap before stopping", color=NAVY)
    fig.legend(loc="outside upper left", ncols=2, frameon=False, labelcolor=NAVY)
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def by_gap(known: pd.DataFrame, model) -> pd.DataFrame:
    """How often undercuts worked in the test seasons, and the model's chance, by the gap beforehand."""
    later = known[known["Year"].isin(TEST) & known["Undercut"]]
    later = later.assign(Chance=model.chance(later["Needed"].to_numpy(), later["Wait"].to_numpy()))
    bins = pd.cut(later["GapBefore"], [0, 1, 2, 3.5], labels=["Under 1 s", "1 to 2 s", "2 to 3.5 s"])
    return later.groupby(bins, observed=True).agg(Tries=("Worked", "size"), Worked=("Worked", "mean"),
                                                  Chance=("Chance", "mean"))


def main() -> None:
    everything = pd.concat([season(y) for y in FIT + TEST], ignore_index=True)
    known = everything.dropna(subset=["TyreGain"]).reset_index(drop=True).astype({"Undercut": bool, "Worked": bool})
    past = known[known["Year"].isin(FIT)]
    model = fit_model(past)
    print(f"No time for one of the stops: {len(everything) - len(known)} exchanges left out")
    print(f"Fitted on {len(past)}: {model.start:.2f} s + {model.per_lap:.2f} s a lap (se {model.per_lap_error:.2f})")

    rows = {str(y): score(model, past, known[known["Year"] == y]) for y in TEST}
    rows["2025 and 2026"] = score(model, past, known[known["Year"].isin(TEST)])
    scores = pd.DataFrame(rows).T.rename_axis("Season")
    print(scores.astype(float).round(3).T.to_string())

    groups = by_gap(known, model)
    print(groups.round(3).to_string())

    by_year = pd.DataFrame({
        y: vars(fit_model(rows)) for y, rows in known.groupby("Year")
    }).T.drop(columns=["weights", "weights_before"]).astype(float)
    sides = known.groupby(["Undercut", "Wait"])["TyreGain"].agg(["median", "size"]).unstack(0)
    print(by_year.round(2).to_string(), sides.round(2).to_string(), sep="\n\n")
    stops = (known["StopGain"].abs() > known["TyreGain"].abs()).mean()
    print(f"\nStop times mattered more than tyres in {stops:.0%}")
    tries = known[known["Undercut"]]
    failed = tries[~tries["Worked"]]
    own = failed["GapAfter"] - failed["Penalty"] + failed["RivalPenalty"] < 0
    penalised = tries[tries["Penalty"] > tries["RivalPenalty"]]
    slow = failed[~own & (failed["GapBefore"] < failed["TyreGain"])]
    print(f"Failed undercuts: {len(failed)}. Lost to a penalty: {own.sum()}. Lost to a slower stop: {len(slow)}")
    print(f"Undercuts with a penalty to serve: {len(penalised)}, worked: {penalised['Worked'].sum()}")
    print("How soon rivals answered:", known.loc[known["Undercut"], "Wait"].value_counts(normalize=True).round(2).to_dict())

    chances = pd.DataFrame({w: model.chance(np.array([0.5, 1.0, 1.5, 2.0, 2.5, 3.0]), w)
                            for w in range(1, MAX_WAIT + 1)}, index=[0.5, 1.0, 1.5, 2.0, 2.5, 3.0])
    chances["Before"] = model.chance(chances.index.to_numpy())
    chances.index.name = "Gap"
    print(chances.round(2).to_string())

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    columns = ["Year", "Circuit", "Lap", "First", "Rival", "Undercut", "Wait", "GapBefore", "GapAfter",
               "Gain", "StopGain", "TyreGain", "Penalty", "RivalPenalty", "Worked", "Traffic", "NewCompound", "RivalAge"]
    known[columns].round(3).to_csv(results / "exchanges.csv", index=False)
    scores.astype(float).round(4).to_csv(results / "test.csv")
    chances.round(3).to_csv(results / "chances.csv")
    # For the pit wall dashboard, which works out the same chances in the browser.
    (results / "model.json").write_text(json.dumps(
        {"start": round(model.start, 3), "per_lap": round(model.per_lap, 3),
         "weights": [round(w, 3) for w in model.weights],
         "weights_before": [round(w, 3) for w in model.weights_before]}) + "\n")
    plot_gain(known, model, ASSETS / "undercut-gain.png")
    plot_success(groups, ASSETS / "undercut-success.png")


if __name__ == "__main__":
    main()
