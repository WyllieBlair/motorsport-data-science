"""Split qualifying pace into driver and car.

The gap to the fastest car, in percent of lap time, is modelled as

    season + car (one per team and season) + team's weekend
           + driver + career steps + driver's form that season + noise

A career step is a lasting change in a driver's level, one for each season after
their first, so a level can rise with experience and fall with age. Form is a
change that lasts only one season. Steps are optional, to test whether they help.

Every part except the season average is a random effect: a value drawn from a
normal distribution whose spread is estimated from the data. Teammates separate
drivers from cars, and drivers who change teams link the teams together.
"""

import sqlite3
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.linalg import cho_factor, cho_solve
from scipy.optimize import minimize

RULE_107 = 7.0  # percent off the pace: slower laps were not real attempts
MISTAKE = 2.0  # percent between teammates: more than this is a spin, damage or rain
MIN_RACES = 5  # shared qualifying sessions for a teammate pair to be tested
PARTS = ("Car", "Weekend", "Driver", "Form", "Noise")
CHANGING = ("Car", "Weekend", "Driver", "Form", "Noise", "Step")


def qualifying_gaps(db: sqlite3.Connection, first: int, last: int) -> pd.DataFrame:
    """Percent off the pace for each driver, where both teammates set a real time.

    Tracks speed up through qualifying, so laps are compared with the best of
    the same segment, using the latest segment that both teammates took part in.
    """
    laps = pd.read_sql(
        """SELECT r.race_id AS Race, r.year AS Year, r.round AS Round, q.driver_id AS Driver,
                  d.name AS Name, q.constructor_id AS Team, q.q1, q.q2, q.q3
           FROM qualifying q JOIN races r USING (race_id) JOIN drivers d USING (driver_id)
           WHERE r.year BETWEEN ? AND ? ORDER BY r.race_id, q.position""", db, params=(first, last))
    gaps = pd.DataFrame(index=laps.index)
    for segment in ("q1", "q2", "q3"):
        gap = 100 * (laps[segment] / laps.groupby("Race")[segment].transform("min") - 1)
        gap = gap.where(gap <= RULE_107)
        group = gap.groupby([laps["Race"], laps["Team"]])
        both = (group.transform("count") == 2) & (laps.groupby(["Race", "Team"])["Team"].transform("size") == 2)
        close = group.transform("max") - group.transform("min") <= MISTAKE
        gaps[segment] = gap.where(both & close)
    laps["Gap"] = gaps["q3"].fillna(gaps["q2"]).fillna(gaps["q1"])
    return laps.dropna(subset="Gap").drop(columns=["q1", "q2", "q3"]).reset_index(drop=True)


def race_places(db: sqlite3.Connection, first: int, last: int) -> pd.DataFrame:
    """Finishing places, for races where both teammates were classified. Gap holds the place."""
    places = pd.read_sql(
        """SELECT r.race_id AS Race, r.year AS Year, r.round AS Round, x.driver_id AS Driver,
                  d.name AS Name, x.constructor_id AS Team, 1.0 * x.position AS Gap
           FROM results x JOIN races r USING (race_id) JOIN drivers d USING (driver_id)
           WHERE x.session = 'race' AND x.classified AND r.year BETWEEN ? AND ?""", db, params=(first, last))
    both = places.groupby(["Race", "Team"])["Team"].transform("size") == 2
    return places[both].reset_index(drop=True)


def race_pace(db: sqlite3.Connection, first: int, last: int) -> pd.DataFrame:
    """Percent off the pace in the race for each driver, where both teammates ran at least half of it.

    Each lap is compared with the field's median on the same lap, which cancels fuel
    load, safety cars and changing weather. A driver's median over the race then
    ignores pit stops and other slow laps.
    """
    laps = pd.read_sql(
        """SELECT r.race_id AS Race, r.year AS Year, r.round AS Round, l.driver_id AS Driver,
                  d.name AS Name, x.constructor_id AS Team, l.lap AS Lap, l.seconds AS Seconds
           FROM lap_times l JOIN races r USING (race_id) JOIN drivers d USING (driver_id)
           JOIN results x ON x.race_id = l.race_id AND x.driver_id = l.driver_id AND x.session = 'race'
           WHERE r.year BETWEEN ? AND ? AND l.lap > 1""", db, params=(first, last))
    laps["Gap"] = 100 * (laps["Seconds"] / laps.groupby(["Race", "Lap"])["Seconds"].transform("median") - 1)
    pace = laps.groupby(["Race", "Year", "Round", "Driver", "Name", "Team"])["Gap"].agg(["median", "size"])
    pace = pace.rename(columns={"median": "Gap", "size": "Laps"}).reset_index()
    pace = pace[pace["Laps"] >= pace.groupby("Race")["Laps"].transform("max") / 2]
    teams = pace.groupby(["Race", "Team"])["Gap"]
    kept = (teams.transform("size") == 2) & (teams.transform("max") - teams.transform("min") <= MISTAKE)
    return pace[kept].reset_index(drop=True)


@dataclass(frozen=True)
class Effects:
    spread: dict[str, float]  # standard deviation of each part, in percent of lap time
    names: pd.DataFrame  # Part, Driver or Team, and Year for each random effect
    mean: np.ndarray
    cov: np.ndarray
    loss: float  # minus the log likelihood, up to a constant shared by models of the same data
    log_cov: np.ndarray | None  # uncertainty of the log spreads, when asked for

    def driver(self, driver: str, year: int | None = None) -> np.ndarray:
        """Weights that pick out one driver's latest level, with their form if a year is given."""
        n = self.names
        chosen = n["Part"].isin(["Driver", "Step"]) & (n["Key"] == driver)
        if year is not None:
            chosen |= (n["Part"] == "Form") & (n["Key"] == driver) & (n["Year"] == year)
        return chosen.to_numpy(float)

    def compare(self, a: str, b: str, year: int | None = None) -> tuple[float, float]:
        """How much slower a is than b in the same car, and the standard error."""
        weights = self.driver(a, year) - self.driver(b, year)
        return float(weights @ self.mean), float(np.sqrt(weights @ self.cov @ weights))


def _design(gaps: pd.DataFrame, steps: bool):
    columns, names = [], []
    for part, key, by_year in (("Car", "Team", True), ("Driver", "Driver", False), ("Form", "Driver", True)):
        year = gaps["Year"] if by_year else pd.Series(0, index=gaps.index)
        codes, levels = pd.factorize(pd.MultiIndex.from_arrays([gaps[key], year]))
        columns.append(np.eye(len(levels))[codes])
        names += [{"Part": part, "Key": k, "Year": y} for k, y in levels]
    if steps:
        raced = gaps[["Driver", "Year"]].drop_duplicates().sort_values(["Driver", "Year"])
        later = raced[raced["Driver"].duplicated()]
        columns.append(((gaps["Driver"].to_numpy()[:, None] == later["Driver"].to_numpy())
                        & (gaps["Year"].to_numpy()[:, None] >= later["Year"].to_numpy())).astype(float))
        names += [{"Part": "Step", "Key": k, "Year": y} for k, y in later.itertuples(index=False)]
    seasons = pd.get_dummies(gaps["Year"]).to_numpy(float)
    return np.hstack(columns), seasons, pd.DataFrame(names)


def fit(gaps: pd.DataFrame, spread: dict[str, float] | None = None, steps: bool = False,
        doubt: bool = False) -> Effects:
    """Estimate the spreads by restricted maximum likelihood, then every effect.

    With doubt, also measure how sharply the likelihood falls away from the best spreads.
    """
    parts = CHANGING if steps else PARTS
    gaps = gaps.sort_values(["Race", "Team"]).reset_index(drop=True)
    z, seasons, names = _design(gaps, steps)
    x = np.hstack([z, seasons])
    y = gaps["Gap"].to_numpy()
    n, q, pairs = len(y), z.shape[1], len(y) // 2
    # Each weekend has two teammates. Their sum and difference are independent.
    total_x, total_y = (x[::2] + x[1::2]) / np.sqrt(2), (y[::2] + y[1::2]) / np.sqrt(2)
    diff_x, diff_y = (x[::2] - x[1::2]) / np.sqrt(2), (y[::2] - y[1::2]) / np.sqrt(2)
    cross = {"t": (total_x.T @ total_x, total_x.T @ total_y, total_y @ total_y),
             "d": (diff_x.T @ diff_x, diff_x.T @ diff_y, diff_y @ diff_y)}
    part = names["Part"].to_numpy()

    def solve(sd: dict[str, float]):
        noise = sd["Noise"] ** 2
        total = noise + 2 * sd["Weekend"] ** 2
        prior = np.concatenate([[sd[p] ** 2 for p in part], np.full(seasons.shape[1], np.inf)])
        lhs = cross["t"][0] / total + cross["d"][0] / noise + np.diag(1 / prior)
        rhs = cross["t"][1] / total + cross["d"][1] / noise
        factor = cho_factor(lhs)
        mean = cho_solve(factor, rhs)
        quad = cross["t"][2] / total + cross["d"][2] / noise - rhs @ mean
        logdet = (2 * np.log(np.diag(factor[0])).sum() + np.log(prior[:q]).sum()
                  + pairs * (np.log(total) + np.log(noise)))
        return (quad + logdet) / 2, factor, mean

    if spread is None:
        start = np.log([0.8, 0.2, 0.2, 0.1, 0.2, 0.05][:len(parts)])
        best = minimize(lambda s: solve(dict(zip(parts, np.exp(s))))[0], start, method="L-BFGS-B",
                        bounds=[(np.log(0.005), np.log(5))] * len(parts))
        spread = dict(zip(parts, np.exp(best.x)))
    loss, factor, mean = solve(spread)
    log_cov = curvature(lambda s: solve(dict(zip(parts, np.exp(s))))[0],
                        np.log(list(spread.values()))) if doubt else None
    cov = cho_solve(factor, np.eye(len(mean)))
    return Effects({k: float(v) for k, v in spread.items()}, names, mean[:q], cov[:q, :q],
                   float(loss), log_cov)


def curvature(loss, at: np.ndarray, step: float = 0.05) -> np.ndarray:
    """Covariance of the estimates, from the second derivatives of the loss."""
    n, moves = len(at), step * np.eye(len(at))
    second = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1):
            a, b = moves[i], moves[j]
            second[i, j] = second[j, i] = (loss(at + a + b) - loss(at + a - b) - loss(at - a + b)
                                           + loss(at - a - b)) / (4 * step**2)
    return np.linalg.inv(second)


def share_ranges(effects: Effects, share, draws: int = 4000, seed: int = 0) -> tuple[float, float]:
    """95% range for a share worked out from the spreads."""
    parts, logs = list(effects.spread), np.log(list(effects.spread.values()))
    drawn = np.exp(np.random.default_rng(seed).multivariate_normal(logs, effects.log_cov, draws))
    low, high = np.quantile([share(dict(zip(parts, d))) for d in drawn], [0.025, 0.975])
    return float(low), float(high)


def teammate_gaps(gaps: pd.DataFrame) -> pd.DataFrame:
    """The typical gap between each pair of teammates in each season."""
    ordered = gaps.sort_values(["Race", "Team", "Driver"])
    a, b = ordered.iloc[::2].reset_index(drop=True), ordered.iloc[1::2].reset_index(drop=True)
    table = pd.DataFrame({"Year": a["Year"], "Team": a["Team"], "A": a["Driver"], "B": b["Driver"],
                          "Gap": a["Gap"] - b["Gap"]})
    grouped = table.groupby(["Year", "Team", "A", "B"])["Gap"]
    pairs = grouped.agg(Gap="median", Races="size").reset_index()
    return pairs[pairs["Races"] >= MIN_RACES].reset_index(drop=True)


def single_race_shares(spread: dict[str, float]) -> dict[str, float]:
    """Share of the differences seen in one race that comes from each part."""
    total = sum(s**2 for s in spread.values())
    return {"RaceCar": (spread["Car"] ** 2 + spread["Weekend"] ** 2) / total,
            "RaceDriver": (spread["Driver"] ** 2 + spread["Form"] ** 2) / total,
            "RaceUnexplained": spread["Noise"] ** 2 / total}


def car_share(spread: dict[str, float]) -> float:
    """Share of the lasting differences in pace that comes from the car."""
    car, driver = spread["Car"] ** 2, spread["Driver"] ** 2 + spread["Form"] ** 2
    return car / (car + driver)


def against_group(effects: Effects, drivers: list[str]) -> pd.DataFrame:
    """Each driver's pace against the average of the group, in the same car."""
    each = np.array([effects.driver(d) for d in drivers])
    weights = each - each.mean(axis=0)
    error = np.sqrt(np.einsum("ij,jk,ik->i", weights, effects.cov, weights))
    return pd.DataFrame({"Driver": drivers, "Gap": weights @ effects.mean, "Error": error})


def validate(gaps: pd.DataFrame, points: pd.DataFrame, first_test: int, steps: bool = False) -> pd.DataFrame:
    """Predict each season's teammate gaps using earlier seasons only.

    Tests pairs whose drivers both have earlier sessions and both raced the year
    before, so that last year's points can make a prediction too.
    """
    pairs, rows = teammate_gaps(gaps), []
    last_year = points.set_index(["Year", "Driver"])["Points"].to_dict()
    for year in range(first_test, int(gaps["Year"].max()) + 1):
        before = gaps[gaps["Year"] < year]
        known, effects = set(before["Driver"]), fit(before, steps=steps)
        for pair in pairs[pairs["Year"] == year].itertuples():
            earlier = [last_year.get((year - 1, d)) for d in (pair.A, pair.B)]
            if pair.A not in known or pair.B not in known or None in earlier:
                continue
            gap, error = effects.compare(pair.A, pair.B)
            s = effects.spread
            # The season's median gap also contains new form and the noise left after averaging.
            spread = np.sqrt(error**2 + 2 * s["Form"] ** 2 + 2 * s.get("Step", 0) ** 2
                             + np.pi * s["Noise"] ** 2 / pair.Races)
            rows.append({"Year": year, "Team": pair.Team, "A": pair.A, "B": pair.B, "Actual": pair.Gap,
                         "Predicted": gap, "Spread": spread, "PointsA": earlier[0], "PointsB": earlier[1]})
    return pd.DataFrame(rows)
