"""Do different cars need different lines? A Formula 1 car against a Supercar.

Fits a Supercar to the author's own iRacing laps at Bathurst, finds its fastest
line at every circuit, and swaps the two cars' lines. Then writes the interactive
map's data to docs/racing-line/circuits/. Run run.py and add_circuits.py first.

Usage: python compare_cars.py
"""

import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # each circuit already has its own process

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import least_squares

import add_circuits
from racelab import circuits, lines, tracks
from racelab.charts import BLUE, DARK, INK, PAPER
from racelab.laptime import Car, drive, lap_time
from run import ASSETS, HERE, MAP, distance, slug_of, style, timed

CARS = ["F1", "Supercar"]
AIR = 1.2  # kg/m3, where no session gives it
MODEL, BEST = "ZB", 3  # the Supercar, and how many of its quickest laps the car is fitted to
FITTED = ["grip", "drag", "power", "traction", "braking"]
CORNERS = ["grip", "traction", "braking"]  # fitted again on a computed line
SUPERCAR = Car(grip=1.5, downforce=1.0, drag=1.0, power=400e3, mass=1450, traction=0.5, braking=0.7)
KEPT = HERE.parents[2] / "data" / "lines"  # solved circuits, so that a stopped run can carry on
RECORDS = {  # Supercars race lap records in seconds, from each circuit's Wikipedia page, 2026-12-30 (Brisbane)
    "Adelaide": 79.4003, "Hidden Valley": 66.5590, "Bathurst": 124.7602, "Phillip Island": 90.9508,
    "Queensland Raceway": 69.2277, "Sandown": 68.2440, "Sydney Motorsport Park": 89.8424, "Symmons Plains": 51.2276,
    "The Bend": 109.4042, "Wanneroo": 53.7293, "Winton": 79.7092}
TESTED = ["Bathurst", "Sandown", "Winton"]  # where the assumptions are varied


def driven() -> list[dict]:
    """The author's Supercar laps at Bathurst: the line taken and the speed along it."""
    laps = []
    for lap, table in add_circuits.read("Bathurst"):
        if MODEL not in lap["car"]:
            continue
        place = table[["Lon", "Lat"]].to_numpy()
        points = circuits.flat(*place.T, tuple(place.mean(axis=0)))
        moved = np.r_[True, np.linalg.norm(np.diff(points, axis=0), axis=1) > 1e-3]
        points, speed = points[moved], table["Speed"].to_numpy()[moved]
        line = tracks.resample(points[::4], lines.STEP)
        step, curvature = tracks.geometry(line)
        along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
        laps.append({"step": step, "curvature": tracks.smooth(curvature, lines.STEP, lines.SMOOTH),
                     "speed": np.interp(np.arange(len(line)) * step.mean(), along, speed),
                     "density": lap["airDensity"], "time": lap["lapTime"], "table": table})
    return sorted(laps, key=lambda lap: lap["time"])


def fit(laps: list[dict], start: Car, names: list[str] = FITTED) -> Car:
    def car(x: np.ndarray) -> Car:
        return start.scaled(**dict(zip(names, x)))

    def errors(x: np.ndarray) -> np.ndarray:
        return np.concatenate([1000 * (1 / drive(car(x), lap["step"], lap["curvature"], lap["density"])
                                       - 1 / lap["speed"])[::3] for lap in laps])

    return car(least_squares(errors, np.ones(len(names)), bounds=(0.1, 6), diff_step=1e-3, loss="soft_l1",
                             max_nfev=30).x)


def on_line(laps: list[dict], track: lines.Track, offset: np.ndarray) -> list[dict]:
    """The same laps as if driven on a computed line, matched by distance round the centre of the track."""
    step, curvature = lines.geometry(track, offset[:, None])
    at = np.arange(len(step)) / len(step)
    return [{**lap, "step": step[:, 0], "curvature": tracks.smooth(curvature, lines.STEP, lines.SMOOTH)[:, 0],
             "speed": np.interp(at, np.maximum.accumulate(lap["table"]["LapDistPct"]), lap["table"]["Speed"], period=1)}
            for lap in laps]


def supercar(laps: list[dict], start: Car) -> Car:
    """Power and drag come from the line really driven. Grip comes from the smoothest computed line.

    A real driver's line is never as good as a computed one, so a car with the grip of the
    real line would be far too quick on it. The F1 car was fitted on smooth computed lines too.
    """
    track = load("Bathurst")
    return fit(on_line(laps, track, lines.smoothest(track)), fit(laps, start), CORNERS)


def load(name: str) -> lines.Track:
    path = add_circuits.TRACKS / f"{slug_of(name)}.csv"
    return lines.prepare(name, np.loadtxt(path, delimiter=",")) if path.exists() else lines.load(name)


def solve(name: str, cars: dict[str, Car], known: dict | None = None, wider: float = 0.0, tag: str = "") -> dict:
    """Every line at one circuit. known holds what run.py already found for the F1 car."""
    path = KEPT / f"{slug_of(name)}{tag}.json"
    asked = {car: [float(v) for v in vars(c).values()] for car, c in cars.items()}
    if path.exists() and (kept := json.loads(path.read_text()))["cars"] == asked:
        return {**kept, "offsets": {k: np.array(v) for k, v in kept["offsets"].items()}}
    track = load(name)
    if wider:
        track = replace(track, low=track.low - wider / 2, high=track.high + wider / 2)
    if known:
        air, flap = known["density"], np.array(known["flap"], dtype=bool)
        offsets = {k: np.array(known["offsets"][k]) for k in ("Smoothest", "Shortest", "F1")}
    else:
        air, flap = AIR, None
        offsets = {"Smoothest": lines.smoothest(track), "Shortest": lines.shortest(track)}
    drs = {"F1": replace(track, flap=flap), "Supercar": track}  # a Supercar has no DRS
    short, smooth, middle = offsets["Shortest"], offsets["Smoothest"], np.zeros(len(track.centre))
    for car in CARS:
        if car not in offsets:
            starts = [lines.blend(drs[car], cars[car], air, short, smooth), middle, short]
            starts += [offsets["F1"]] if car == "Supercar" else []
            offsets[car] = lines.fastest(drs[car], cars[car], air, starts)[0]
    # A search can miss a line that the other car's search found.
    for car, other in zip(CARS, CARS[::-1]):
        both = np.column_stack([offsets[car], offsets[other]])
        score = lines.times(drs[car], both, cars[car], air) + lines.STEER * lines.weave(track, both)
        if score[1] < score[0]:
            offsets[car] = lines.fastest(drs[car], cars[car], air, [offsets[other], offsets[car]])[0]
    found = {"cars": asked, "density": air, "flap": None if flap is None else flap.astype(int).tolist(),
             "offsets": {k: v.tolist() for k, v in offsets.items()}}
    KEPT.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(found))
    return {**found, "offsets": offsets}


def compare(name: str, found: dict, cars: dict[str, Car], wider: float = 0.0) -> dict:
    """What each car loses on the other's line."""
    track, row = load(name), {"Circuit": name}
    if wider:
        track = replace(track, low=track.low - wider / 2, high=track.high + wider / 2)
    own = found["offsets"]
    for car, other in zip(CARS, CARS[::-1]):
        place = replace(track, flap=np.array(found["flap"], dtype=bool) if car == "F1" and found["flap"] else None)
        names = [car, other, "Smoothest", "Shortest"]
        time = lines.times(place, np.column_stack([own[n] for n in names]), cars[car], found["density"])
        row |= {f"{car} time": time[0], f"{car} loses on {other} line": time[1] - time[0],
                f"{car} loses on smoothest": time[2] - time[0], f"{car} loses on shortest": time[3] - time[0]}
    apart = np.abs(own["F1"] - own["Supercar"])
    return row | {"Lines apart": apart.mean(), "Furthest apart": apart.max(),
                  "Record": RECORDS.get(name, np.nan)}


def write(name: str, found: dict, cars: dict[str, Car]) -> dict:
    """One circuit's file for the map, and its line in the list."""
    track, own = load(name), found["offsets"]
    source = "laps" if name in add_circuits.DRIVEN else "osm" if name in RECORDS else "tum"
    data = {"name": name, "source": source, "step": lines.STEP,
            "centre": (track.centre - track.centre.mean(axis=0)).round(2).tolist(),
            "low": (track.low - lines.HALF_CAR).round(2).tolist(),
            "high": (track.high + lines.HALF_CAR).round(2).tolist(), "density": found["density"], "flap": found["flap"],
            "offsets": {n: own[n].round(2).tolist() for n in [*CARS, "Smoothest", "Shortest"]}, "cars": {}}
    for car in CARS:
        place = replace(track, flap=np.array(found["flap"], dtype=bool) if car == "F1" and found["flap"] else None)
        data["cars"][car] = {n: timed(place, own[n], cars[car], found["density"]) for n in data["offsets"]}
    (MAP / f"{slug_of(name)}.json").write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
    return {"slug": slug_of(name), "name": name, "source": source}


def closest(laps: list[dict], found: dict) -> pd.DataFrame:
    """How far the author's real laps ran from each computed line at Bathurst, in metres."""
    track = load("Bathurst")
    where, _ = circuits.lay_out([table for _, table in add_circuits.read("Bathurst")])
    mine = [i for i, (lap, _) in enumerate(add_circuits.read("Bathurst")) if MODEL in lap["car"]]
    corners = np.abs(tracks.smooth(lines.geometry(track, np.zeros((len(track.centre), 1)))[1], lines.STEP, 30))[:, 0]
    bends = corners > 1 / 400
    rows = []
    for name in [*CARS, "Smoothest", "Shortest"]:
        away = [distance(track.points(found["offsets"][name]), where[i])[bends].mean() for i in mine]
        rows.append({"Line": name, "MetresAway": np.mean(away), "Least": min(away), "Most": max(away)})
    return pd.DataFrame(rows)


def plot(table: pd.DataFrame, path: Path) -> None:
    shown = table.sort_values("Supercar loses on F1 line").reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(8, 1.4 + 0.36 * len(shown)), layout="constrained", facecolor=PAPER)
    style(ax, "x")
    for column, colour, marker, label in (("Supercar loses on F1 line", BLUE, "o", "Supercar on the F1 car's line"),
                                          ("F1 loses on Supercar line", DARK, "D", "F1 car on the Supercar's line")):
        ax.scatter(shown[column], shown.index, s=60, color=colour, marker=marker, edgecolor=INK, linewidth=0.8,
                   zorder=3, label=label)
    ax.set_yticks(shown.index, shown["Circuit"])
    ax.set_xlim(left=0)
    ax.set_xlabel("Seconds a lap lost by borrowing the other car's fastest line", color=INK)
    fig.legend(loc="outside upper left", ncols=2, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def main() -> None:
    results = HERE / "results"
    formula = Car(**pd.read_csv(results / "car.csv", index_col="Property")["Value"])
    laps = driven()
    # The laps cannot show how quickly the car could change direction at most, so both cars share the F1 car's limit.
    start = replace(SUPERCAR, agility=formula.agility)
    cars = {"F1": formula, "Supercar": supercar(laps[:BEST], start)}
    known = {}
    for path in MAP.glob("*.json"):
        if path.stem != "index" and (data := json.loads(path.read_text()))["source"] == "tum":
            known[data["name"]] = data
    names = [*known, *RECORDS]
    with ProcessPoolExecutor() as pool:
        found = dict(zip(names, pool.map(solve, names, [cars] * len(names), [known.get(n) for n in names])))
        table = pd.DataFrame([compare(n, found[n], cars) for n in names])
        table.round(3).to_csv(results / "cars.csv", index=False)
        print(table.round(2).to_string())
        # Do the answers hold if the track is wider or narrower, or the car has less or more downforce?
        cases = [("Track 2 m wider", 2.0, cars), ("Track 2 m narrower", -2.0, cars)]
        cases += [(f"Supercar downforce {d}", 0.0, {**cars, "Supercar": supercar(laps[:BEST], replace(start, downforce=d))})
                  for d in (0.3, 2.0)]
        jobs = [(case, name, wider, c) for case, wider, c in cases for name in TESTED]
        solved = pool.map(solve, [j[1] for j in jobs], [j[3] for j in jobs], [None] * len(jobs), [j[2] for j in jobs],
                          ["-" + slug_of(j[0]) for j in jobs])
        varied = pd.DataFrame([{"Case": j[0], **compare(j[1], f, j[3], j[2])} for j, f in zip(jobs, solved)])
    base = table[table["Circuit"].isin(TESTED)].assign(Case="As published")
    pd.concat([base, varied])[["Case", *table.columns]].round(3).to_csv(results / "assumptions.csv", index=False)

    pd.DataFrame({n: {k: getattr(c, k) for k in [*FITTED, "downforce", "mass", "agility", "open_drag"]}
                  for n, c in cars.items()}).round(4).to_csv(results / "both-cars.csv", index_label="Property")
    bathurst = load("Bathurst")
    placed = on_line(laps, bathurst, found["Bathurst"]["offsets"]["Smoothest"])
    check = [{"Lap": i + 1, "Fitted": i < BEST, "Seconds": lap["time"], "Simulated": float(lap_time(speed, lap["step"])),
              "SpeedError": 3.6 * np.sqrt(((speed - lap["speed"]) ** 2).mean())} for i, lap in enumerate(placed)
             for speed in [drive(cars["Supercar"], lap["step"], lap["curvature"], lap["density"])]]
    pd.DataFrame(check).round(2).to_csv(results / "bathurst-laps.csv", index=False)
    near = closest(laps, found["Bathurst"])
    near.round(2).to_csv(results / "bathurst-lines.csv", index=False)
    listed = [write(n, found[n], cars) for n in names]
    (MAP / "index.json").write_text(json.dumps(sorted(listed, key=lambda c: c["name"])) + "\n", encoding="utf-8")
    plot(table, ASSETS / "racing-line-cars.png")
    print(cars, pd.DataFrame(check).round(2), near.round(2), varied.round(2).to_string(), sep="\n")


if __name__ == "__main__":
    main()
