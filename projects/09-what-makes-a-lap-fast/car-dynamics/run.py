"""Work out the forces on the car round 12 real pole laps, and what limits it at each point.

Uses the car and the circuits of the lap time simulation (project 09) and the wear
rates of the tyre degradation model (project 04). Writes tables to results/, the
figures to docs/assets/ and the laps of the interactive page to docs/car-dynamics/.

Usage: python run.py
"""

import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # each circuit already has its own process

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from racelab import forces, telemetry, tracks
from racelab.carfit import STEP, Circuit, load
from racelab.laptime import G, Car

HERE = Path(__file__).parent
PROJECTS, DOCS = HERE.parents[1], HERE.parents[2] / "docs"
LAPS = DOCS / "car-dynamics" / "circuits"
NAVY, DARK, WHITE, ACCENT, GRID, GREY = "#111111", "#404040", "#ffffff", "#ed2024", "#dedede", "#8c8c8c"
COLOURS = {"Power": DARK, "Brakes": ACCENT, "Corner": GREY}
NAMES = {"Power": "Flat out: held back by power and drag", "Brakes": "Braking", "Corner": "In a corner: held back by grip"}
BANDS = np.array([60, 100, 140, 180, 220, 260, 300])  # km/h
RACE_LAPS = {"Sakhir": 57, "Suzuka": 53, "Shanghai": 56, "Montreal": 70, "Spielberg": 71, "Silverstone": 52,
             "Hungaroring": 70, "Spa-Francorchamps": 44, "Monza": 53, "Austin": 56, "Mexico City": 71, "Interlagos": 71}
BURNED = 100.0  # kg of fuel used in a race, assumed: the rules allowed up to 110
REGULAR = 0.95  # the share of samples below what the car can regularly do


def read(weekend: tuple[str, int]) -> tuple[Circuit, telemetry.Trace]:
    name, year = weekend
    session, rows = telemetry.load_session(year, name)
    return load(name, year), session.traces[telemetry.pole_lap(session, rows)]


def style(ax, axis: str = "both") -> None:
    ax.set_facecolor(WHITE)
    ax.grid(axis=axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=NAVY)


def save(fig, name: str) -> None:
    fig.savefig(DOCS / "assets" / name, dpi=200, facecolor=WHITE)
    plt.close(fig)


def by_speed(laps: list[forces.Forces]) -> pd.DataFrame:
    """The forces the pole laps regularly reached in each band of speed, in g."""
    join = {n: np.concatenate([getattr(f, n) for f in laps]) for n in ("speed", "side", "ahead", "drag", "downforce", "limit")}
    table = pd.DataFrame(join)
    table["Band"] = pd.cut(3.6 * table["speed"], BANDS)
    groups = table.groupby("Band", observed=True)
    braking = table[table["limit"] == forces.LIMITS.index("Brakes")].groupby("Band", observed=True)
    return pd.DataFrame({
        "Cornering": groups["side"].apply(lambda v: v.abs().quantile(REGULAR)),
        "Slowing": -braking["ahead"].quantile(1 - REGULAR),
        "SpeedingUp": groups["ahead"].quantile(REGULAR), "Drag": groups["drag"].median(),
        "Downforce": groups["downforce"].median()}).rename(index=lambda b: f"{b.left} to {b.right}")


def left_out(table: pd.DataFrame) -> pd.DataFrame:
    """Predict each circuit's wear from the others: from their tyre work, and from their average alone."""
    rows = []
    for name in table.index:
        rest, own = table.drop(name), table.loc[name]
        line = np.polyfit(rest["TyreWork"], rest["Wear"], 1)
        rows.append({"Circuit": name, "Wear": own["Wear"], "FromWork": np.polyval(line, own["TyreWork"]),
                     "FromAverage": rest["Wear"].mean()})
    return pd.DataFrame(rows).set_index("Circuit")


def fuel_check(per_percent: pd.Series, mass: float) -> pd.DataFrame:
    """Seconds a lap gained as fuel burns off: from the car model, and as measured in races up to 2025."""
    races = pd.read_csv(PROJECTS / "04-tyres-and-race-pace" / "tyre-wear" / "results" / "races.csv").dropna(subset=["Fuel"])
    measured = -races[races["Year"] <= 2025].groupby("Circuit")["Fuel"].mean()
    model = per_percent / (mass / 100) * BURNED / pd.Series(RACE_LAPS)
    return pd.DataFrame({"Model": model, "Measured": measured}).dropna()


def write_lap(circuit: Circuit, f: forces.Forces, car: Car) -> dict:
    """One lap for the interactive page. The line is the TUM database's, turned so its start is the finish line."""
    points = tracks.resample(tracks.read("racelines", circuit.name), STEP)
    start = int(round(float(np.interp(0, *_unwrapped(circuit))) * len(points))) % len(points)
    turn = lambda values, digits: np.roll(values, -start, axis=0).round(digits).tolist()  # noqa: E731
    time = np.r_[0, np.cumsum(np.roll(f.seconds, -start))]
    data = {"name": circuit.name, "year": circuit.year, "driver": circuit.driver, "seconds": round(circuit.pole, 3),
            "step": round(float(circuit.step.mean()), 3), "grip": round(car.grip, 3), "line": turn(points, 1),
            "time": time.round(3).tolist(), "speed": turn(3.6 * f.speed, 0), "throttle": turn(f.throttle, 0),
            "brake": turn(f.brake, 1), "side": turn(f.side, 2), "ahead": turn(f.ahead, 2), "drag": turn(f.drag, 2),
            "downforce": turn(f.downforce, 2), "limit": turn(f.limit, 0)}
    slug = circuit.name.lower().replace(" ", "-")
    (LAPS / f"{slug}.json").write_text(json.dumps(data, separators=(",", ":")).replace(".0,", ",").replace(".0]", "]"))
    return {"file": slug, "name": circuit.name}


def _unwrapped(circuit: Circuit) -> tuple[np.ndarray, np.ndarray]:
    """Metres from the finish line, and place on the drawn line without a jump at its own start."""
    place = np.unwrap(circuit.where, period=1)
    return np.linspace(0, 1, len(place)), place


def plot_limits(shares: pd.DataFrame) -> None:
    rows = shares.sort_values("Power")
    fig, ax = plt.subplots(figsize=(9.5, 6), layout="constrained", facecolor=WHITE)
    style(ax, "x")
    left = np.zeros(len(rows))
    for name in ("Power", "Corner", "Brakes"):
        width = 100 * rows[name].to_numpy()
        ax.barh(range(len(rows)), width, left=left, height=0.68, color=COLOURS[name], edgecolor=WHITE, lw=2, label=NAMES[name])
        for i, (w, l) in enumerate(zip(width, left)):
            ax.text(l + w / 2, i, f"{w:.0f}%", ha="center", va="center", color=WHITE if name == "Power" else NAVY)
        left += width
    ax.set_yticks(range(len(rows)), rows.index)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of the pole lap's time, percent", color=NAVY)
    fig.legend(loc="outside upper left", ncols=3, frameon=False, labelcolor=NAVY, fontsize=9.5)
    save(fig, "car-dynamics.png")


def plot_speed(table: pd.DataFrame) -> None:
    middle = (BANDS[1:] + BANDS[:-1]) / 2
    fig, ax = plt.subplots(figsize=(9.5, 5), layout="constrained", facecolor=WHITE)
    style(ax, "y")
    looks = {"Cornering": (NAVY, "Cornering", "o"), "Slowing": (ACCENT, "Slowing down", "s"),
             "SpeedingUp": (DARK, "Speeding up", "^")}
    for name, (colour, label, marker) in looks.items():
        ax.plot(middle, table[name], color=colour, lw=2.6, marker=marker, ms=8, markeredgecolor=NAVY, label=label)
    ax.plot(middle, table["Downforce"], color=GREY, lw=2, ls="--", label="Downforce pressing the car down (estimated)")
    ax.set_xticks(middle, [b.replace(" to ", "\nto ") for b in table.index])
    ax.set_ylim(0)
    ax.set_ylabel("Force, as a multiple of the car's weight (g)", color=NAVY)
    ax.set_xlabel("Speed, km/h", color=NAVY)
    fig.legend(loc="outside upper left", ncols=4, frameon=False, labelcolor=NAVY, fontsize=9.5)
    save(fig, "car-dynamics-speed.png")


def plot_wear(table: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(9.5, 5.6), layout="constrained", facecolor=WHITE)
    style(ax)
    work = table["TyreWork"]
    line = np.polyfit(work, table["Wear"], 1)
    ends = np.array([work.min(), work.max()])
    ax.plot(ends, np.polyval(line, ends), color=GREY, lw=2, ls="--")
    ax.scatter(work, table["Wear"], s=90, color=DARK, edgecolor=NAVY, zorder=3)
    for name, row in table.iterrows():
        # Three circuits sit close together, so their names go round them.
        place, side = {"Spielberg": ((-9, 0), "right"), "Hungaroring": ((0, 15), "center"),
                       "Interlagos": ((0, -15), "center")}.get(name, ((9, 0), "left"))
        ax.annotate(name, (row["TyreWork"], row["Wear"]), xytext=place, textcoords="offset points", va="center",
                    ha=side, color=NAVY)
    ax.set_ylim(0)
    ax.set_xlim(work.min() - 6, work.max() + 18)
    ax.set_xlabel("Work done by the tyres on one lap (average circuit = 100)", color=NAVY)
    ax.set_ylabel("Measured tyre wear, seconds lost per lap of age", color=NAVY)
    save(fig, "tyre-work.png")


def main() -> None:
    source = PROJECTS / "09-what-makes-a-lap-fast" / "lap-time-simulation" / "results"
    car = Car(**pd.read_csv(source / "car.csv", index_col="Property")["Value"].to_dict())
    weekends = pd.read_csv(source / "validation.csv")[["Circuit", "Year"]].itertuples(index=False, name=None)
    with ProcessPoolExecutor() as pool:
        loaded = list(pool.map(read, weekends))
    names = [c.name for c, _ in loaded]
    laps = [forces.forces(c, t, car) for c, t in loaded]

    shares = pd.DataFrame([f.share() for f in laps], index=pd.Index(names, name="Circuit"), columns=forces.LIMITS)
    gains = pd.read_csv(source / "sensitivity.csv", index_col="Circuit")
    wear = pd.read_csv(PROJECTS / "04-tyres-and-race-pace" / "tyre-wear" / "results" / "circuits.csv", index_col="Circuit")["Mean"]
    shares["TyreWork"] = [forces.tyre_work(f) for f in laps]
    shares["TyreWork"] *= 100 / shares["TyreWork"].mean()
    shares["Length"] = [c.step.sum() / 1000 for c, _ in loaded]
    shares["Wear"] = wear.reindex(names)
    worn = shares.dropna(subset="Wear")
    speeds = by_speed(laps)
    guesses = left_out(worn)

    results = HERE / "results"
    results.mkdir(exist_ok=True)
    LAPS.mkdir(parents=True, exist_ok=True)
    shares.round(4).to_csv(results / "circuits.csv")
    speeds.round(2).to_csv(results / "forces-by-speed.csv", index_label="Speed")
    guesses.round(4).to_csv(results / "wear-from-work.csv")
    fuel = fuel_check(gains["mass"], car.mass)
    fuel.round(4).to_csv(results / "fuel.csv", index_label="Circuit")
    index = [write_lap(c, f, car) for (c, _), f in zip(loaded, laps)]
    (LAPS / "index.json").write_text(json.dumps(sorted(index, key=lambda c: c["name"])))
    plot_limits(shares)
    plot_speed(speeds)
    plot_wear(worn)

    print(shares.round(3).to_string(), speeds.round(2).to_string(), guesses.round(3).to_string(), sep="\n")
    print("Average share:", shares[forces.LIMITS].mean().round(3).to_dict())
    even = np.sqrt(2 * car.mass * G / (1.2 * car.downforce))
    print(f"Downforce equals weight at {3.6 * even:.0f} km/h")
    drag = np.concatenate([f.drag for f in laps])
    flat = np.concatenate([(f.limit == 0) & (f.speed * 3.6 > 300) for f in laps])
    print(f"Drag above 300 km/h when flat out: {np.median(drag[flat]):.2f} g")
    checks = {"power gain v time flat out": (gains["power"], shares["Power"]),
              "drag worth v time flat out": (gains["DragWorth"], shares["Power"]),
              "grip gain v time in corners": (gains["grip"], shares["Corner"]),
              "measured fuel effect v model": (fuel["Measured"], fuel["Model"]),
              "wear v tyre work": (worn["Wear"], worn["TyreWork"]), "wear v lap length": (worn["Wear"], worn["Length"]),
              "wear v tyre work per km": (worn["Wear"], worn["TyreWork"] / worn["Length"])}
    for label, (a, b) in checks.items():
        rank, chance = spearmanr(a.loc[b.index], b)
        print(f"{label}: rank correlation {rank:.2f}, chance {chance:.3f}, {len(b)} circuits")
    print("Seconds a lap from fuel burn:", fuel.mean().round(3).to_dict())
    miss = guesses[["FromWork", "FromAverage"]].sub(guesses["Wear"], axis=0).abs()
    print("Average miss predicting an unseen circuit:", miss.mean().round(4).to_dict(),
          "work closer at", int((miss["FromWork"] < miss["FromAverage"]).sum()), "of", len(miss))


if __name__ == "__main__":
    main()
