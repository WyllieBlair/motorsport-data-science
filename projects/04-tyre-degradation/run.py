"""Fit the tyre model to every dry race, pool the results and draw the figure.

Usage: python run.py [--years 2023 2024 2025 2026]

Writes tables to results/ and the figure to docs/assets/.
"""

import argparse
import warnings
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab import openf1
from racelab.pace import MIN_SEPARATION, separation
from racelab.tyres import DRY, clean_laps, degradation, fit, pool, validate

MAX_WET = 0.05  # share of laps on wet-weather tyres
NO_DATA = {(2023, "Imola"), (2026, "Sakhir"), (2026, "Jeddah")}  # listed, but no timing
NEW_CARS = 2026  # first season of the new rules
METHODS = ["Model", "Shared trend", "No change"]
NAMES = {"Yas Marina Circuit": "Yas Marina"}

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "tyre-degradation.png"
INK, MUTED, TEAL, PAPER, GRID = "#001f27", "#4a636b", "#025f73", "#f8f8ff", "#d3e0e5"


def contrast(result, weights: dict[str, float]) -> tuple[float, float]:
    """A weighted sum of the compounds' wear rates, with its standard error."""
    vector = np.zeros(len(result.params))
    for compound, weight in weights.items():
        vector[result.params.index.get_loc(f"C(Compound)[{compound}]:TyreLife")] = weight
    error = float(np.sqrt(vector @ result.cov_params().to_numpy() @ vector))
    return float(vector @ result.params.to_numpy()), error


def study(job: tuple[int, str]) -> dict:
    year, circuit = job
    raw = openf1.race_laps(year, circuit)
    race = {"Year": year, "Circuit": circuit, "Excluded": ""}
    if raw["Compound"].isin(["INTERMEDIATE", "WET"]).mean() > MAX_WET:
        return {"race": race | {"Excluded": "wet"}}
    clean = clean_laps(raw)
    if clean.empty or separation(clean) < MIN_SEPARATION:
        return {"race": race | {"Excluded": "fuel and tyre wear not separable"}}
    result = fit(clean)
    used = [c for c in DRY if c in set(clean["Compound"])]
    average, error = contrast(result, {c: 1 / len(used) for c in used})
    with warnings.catch_warnings():  # a fold can lose a compound's only drivers
        warnings.simplefilter("ignore")
        errors = validate(clean)[METHODS].abs().mean()
    wear = degradation(result, clean).assign(
        Year=year, Circuit=circuit, Error=[contrast(result, {c: 1})[1] for c in used])
    steps = [{"Year": year, "Circuit": circuit, "Step": f"{a} minus {b}",
              **dict(zip(["SecPerLap", "Error"], contrast(result, {a: 1, b: -1})))}
             for a, b in combinations(used, 2)]
    return {"race": race | {"Laps": len(clean), "Wear": average, "Error": error,
                            "Fuel": result.params["LapNumber"], **errors},
            "wear": wear, "steps": pd.DataFrame(steps)}


def pooled(table: pd.DataFrame, by: str, value: str = "SecPerLap") -> pd.DataFrame:
    rows = {k: pool(g[value], g["Error"]) for k, g in table.groupby(by, sort=False) if len(g) > 1}
    return pd.DataFrame(rows).T.rename_axis(by).astype({"Races": int})


def carry_over(races: pd.DataFrame) -> pd.DataFrame:
    """Predict each race's wear from earlier seasons, at that circuit or at all of them."""
    rows = []
    for race in races.itertuples():
        past = races[races["Year"] < race.Year]
        same = past[past["Circuit"] == race.Circuit]
        if len(same):
            rows.append({"Year": race.Year, "Circuit": race.Circuit, "Actual": race.Wear,
                         "Same circuit": same["Wear"].mean(), "All circuits": past["Wear"].mean()})
    return pd.DataFrame(rows)


def interval(difference: pd.Series) -> str:
    """Mean difference with a 95% interval from resampling races."""
    values = difference.to_numpy()
    draws = values[np.random.default_rng(0).integers(0, len(values), (10_000, len(values)))].mean(axis=1)
    low, high = np.percentile(draws, [2.5, 97.5])
    return f"{values.mean():+.3f} ({low:+.3f} to {high:+.3f}), {(values < 0).sum()} of {len(values)} races below 0"


def plot(circuits: pd.DataFrame, races: pd.DataFrame, path: Path) -> None:
    rows = circuits.sort_values("Mean").reset_index()
    fig, ax = plt.subplots(figsize=(8, 1.2 + 0.33 * len(rows)), layout="constrained", facecolor=PAPER)
    ax.set_facecolor(PAPER)
    where = rows["Circuit"].map(dict(zip(rows["Circuit"], rows.index)))
    dots = races[races["Circuit"].isin(rows["Circuit"])]
    ax.scatter(dots["Wear"], dots["Circuit"].map(dict(zip(rows["Circuit"], where))), s=26,
               facecolor=PAPER, edgecolor=TEAL, lw=1.2, zorder=2, label="One race")
    ax.scatter(rows["Mean"], where, s=80, color=TEAL, zorder=3, label="All races at the circuit")
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_yticks(where, rows["Circuit"].replace(NAMES), color=INK)
    ax.set_ylim(-0.7, len(rows) - 0.3)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    ax.set_xlabel("Seconds lost per lap of tyre age, averaged over the compounds used", color=MUTED)
    ax.legend(loc="lower right", frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--years", type=int, nargs="+", default=[2023, 2024, 2025, 2026])
    years = parser.parse_args().years
    listed = [(y, c) for y in years
              for c in openf1.get("sessions", year=y, session_name="Race")["circuit_short_name"]]
    with ProcessPoolExecutor() as workers:
        studies = list(workers.map(study, [job for job in listed if job not in NO_DATA]))

    everything = pd.DataFrame([s["race"] for s in studies])
    races = everything[everything["Excluded"] == ""].drop(columns="Excluded")
    wear = pd.concat([s["wear"] for s in studies if "wear" in s], ignore_index=True)
    steps = pd.concat([s["steps"] for s in studies if "steps" in s], ignore_index=True)
    print(everything["Excluded"].replace("", "used").value_counts().to_string())

    compounds, softer = pooled(wear, "Compound").reindex(DRY), pooled(steps, "Step")
    circuits = pooled(races, "Circuit", "Wear")
    era = races["Year"].ge(NEW_CARS).map({False: f"Before {NEW_CARS}", True: f"From {NEW_CARS}"})
    eras = pooled(races.assign(Era=era), "Era", "Wear")
    carried = carry_over(races)

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    for name, table in {"races": everything, "degradation": wear, "carry-over": carried}.items():
        table.round(4).to_csv(results / f"{name}.csv", index=False)
    for name, table in {"compounds": compounds, "steps": softer, "circuits": circuits, "eras": eras}.items():
        table.round(4).to_csv(results / f"{name}.csv")
        print(f"\n{table.round(3).to_string()}")
    SITE_FIGURE.parent.mkdir(parents=True, exist_ok=True)
    plot(circuits, races, SITE_FIGURE)

    print("\nPrediction error, seconds:", races[METHODS].mean().round(3).to_dict())
    print("Model minus shared trend:", interval(races["Model"] - races["Shared trend"]))
    print("Model minus no change:", interval(races["Model"] - races["No change"]))
    miss = carried[["Same circuit", "All circuits"]].sub(carried["Actual"], axis=0).abs()
    print("\nPredicting next season's wear:", miss.mean().round(4).to_dict())
    print("Same circuit minus all circuits:", interval(miss["Same circuit"] - miss["All circuits"]))
    new = carried[carried["Year"] >= NEW_CARS]
    print(f"\n{NEW_CARS} wear minus earlier wear at the same circuits:", interval(new["Actual"] - new["Same circuit"]))


if __name__ == "__main__":
    main()
