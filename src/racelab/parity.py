"""Measure how much a Supercar's make is worth, apart from its team and driver.

Finishing places become scores with the same spread in every race, averaged over
a round. The score of a driver at a round is modelled as

    season + make + team + team's season + driver + driver's form that season + noise

Season and make are estimated directly. The rest are random effects: values drawn
from a normal distribution whose spread is estimated from the data. Drivers and
teams that change make are what separate the make from the people running it.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.linalg import cho_factor, cho_solve
from scipy.optimize import minimize
from scipy.stats import norm
from scipy.stats import t as t_dist

RANDOM = {"Team": ("Team",), "TeamSeason": ("Team", "Year"), "Driver": ("Driver",), "Form": ("Driver", "Year")}
FORD, GM = "Ford", "GM"  # GM is Holden until 2022 and Chevrolet from 2023


def round_scores(places: pd.DataFrame) -> pd.DataFrame:
    """Each driver's average score at each round. Higher is better, and 0 is mid-field.

    Needs Year, Round, Race, Driver, Team, Make and Place, one row per classified car.
    """
    rank = places.groupby(["Year", "Race"])["Place"].rank()
    size = places.groupby(["Year", "Race"])["Place"].transform("size")
    scored = places.assign(Score=-norm.ppf((rank - 0.375) / (size + 0.25)))
    keys = ["Year", "Round", "Driver", "Team", "Make"]
    return scored.groupby(keys, as_index=False).agg(Score=("Score", "mean"), Races=("Score", "size"))


@dataclass(frozen=True)
class Parity:
    spread: dict[str, float]  # standard deviation of each random part and the noise
    names: list[tuple]  # one per column: (part, key, ...)
    mean: np.ndarray
    cov: np.ndarray

    def pick(self, *name) -> np.ndarray:
        return np.array([n == name for n in self.names], float)

    def ford_gap(self, years: list[int]) -> tuple[float, float]:
        """Ford minus GM, averaged over the seasons, and its standard error."""
        weights = sum(self.pick("Ford", y) for y in years) / len(years)
        return float(weights @ self.mean), float(np.sqrt(weights @ self.cov @ weights))

    def effect(self, *name) -> float:
        return float(self.pick(*name) @ self.mean)


def _design(scores: pd.DataFrame):
    columns, names = [], []
    for part, keys in RANDOM.items():
        codes, levels = pd.factorize(pd.MultiIndex.from_frame(scores[list(keys)]) if len(keys) > 1
                                     else scores[keys[0]])
        columns.append(np.eye(len(levels))[codes])
        names += [(part, *(k if isinstance(k, tuple) else (k,))) for k in levels]
    q = len(names)
    for year in sorted(scores["Year"].unique()):
        now = scores["Year"] == year
        columns.append(now.to_numpy(float)[:, None])
        names.append(("Season", year))
        if {FORD, GM} <= set(scores.loc[now, "Make"]):
            columns.append((now & (scores["Make"] == FORD)).to_numpy(float)[:, None])
            names.append(("Ford", year))
    for make in sorted(set(scores["Make"]) - {FORD, GM}):
        columns.append((scores["Make"] == make).to_numpy(float)[:, None])
        names.append(("Make", make))
    return np.hstack(columns), names, q


def _form_links(names: list[tuple]) -> list[np.ndarray]:
    """The columns that hold each driver's form, in order of season."""
    seasons = {}
    for i, name in enumerate(names):
        if name[0] == "Form":
            seasons.setdefault(name[1], []).append((name[2], i))
    return [np.array(sorted(s)) for s in seasons.values()]


def fit(scores: pd.DataFrame, spread: dict[str, float] | None = None, carry_over: bool = False) -> Parity:
    """Estimate the spreads by restricted maximum likelihood, then every effect.

    With carry_over, a driver's form in one season is allowed to resemble the season
    before. How closely is estimated too, and returned as spread["Carry"].
    """
    x, names, q = _design(scores)
    y = scores["Score"].to_numpy()
    xx, xy, yy = x.T @ x, x.T @ y, y @ y
    parts = [*RANDOM, "Noise"]
    links = _form_links(names) if carry_over else []

    def solve(sd: dict[str, float]):
        noise = sd["Noise"] ** 2
        prior = np.array([sd[n[0]] ** 2 for n in names[:q]])
        lhs = xx / noise + np.diag(np.concatenate([1 / prior, np.zeros(len(names) - q)]))
        linked = 0.0
        for link in links:
            years, at = link.T
            shape = sd["Carry"] ** np.abs(years[:, None] - years)
            lhs[np.ix_(at, at)] += (np.linalg.inv(shape) - np.eye(len(at))) / sd["Form"] ** 2
            linked += np.linalg.slogdet(shape)[1]
        factor = cho_factor(lhs)
        mean = cho_solve(factor, xy / noise)
        loss = (yy / noise - (xy / noise) @ mean + 2 * np.log(np.diag(factor[0])).sum()
                + np.log(prior).sum() + linked + len(y) * np.log(noise)) / 2
        return loss, factor, mean

    if spread is None:
        def unpack(values: np.ndarray) -> dict[str, float]:
            sd = dict(zip(parts, np.exp(values)))
            return sd | {"Carry": values[-1]} if carry_over else sd

        start, bounds = list(np.log([0.3, 0.2, 0.3, 0.2, 0.6])), [(np.log(0.01), np.log(3))] * len(parts)
        if carry_over:
            start, bounds = start + [0.5], bounds + [(0.01, 0.98)]
        best = minimize(lambda v: solve(unpack(v))[0], start, method="L-BFGS-B", bounds=bounds)
        spread = {k: float(v) for k, v in unpack(best.x).items()}
    _, factor, mean = solve(spread)
    return Parity(spread, names, mean, cho_solve(factor, np.eye(len(mean))))


def raw_gap(scores: pd.DataFrame, years: list[int]) -> float:
    """Ford's average score minus GM's, with no allowance for teams or drivers."""
    chosen = scores[scores["Year"].isin(years)]
    means = chosen.groupby(["Year", "Make"])["Score"].mean().unstack()
    return float((means[FORD] - means[GM]).mean())


def equal_numbers(model: Parity, scores: pd.DataFrame) -> dict[str, float]:
    """How the gap between the makes moves with how many cars each has.

    A line is fitted through the seasons' gaps against the log of Ford's cars per GM car.
    Level is the gap it gives where the two have the same number of cars.
    """
    cars = scores.groupby(["Year", "Make"])["Races"].sum().unstack()
    years = [n[1] for n in model.names if n[0] == "Ford"]
    chosen = np.array([model.pick("Ford", y) for y in years])
    gaps, precision = chosen @ model.mean, np.linalg.inv(chosen @ model.cov @ chosen.T)
    x = np.column_stack([np.ones(len(years)), np.log(cars.loc[years, FORD] / cars.loc[years, GM])])
    cov = np.linalg.inv(x.T @ precision @ x)
    level, slope = cov @ x.T @ precision @ gaps
    return {"Level": level, "LevelError": np.sqrt(cov[0, 0]), "Slope": slope, "SlopeError": np.sqrt(cov[1, 1])}


def best_cars(scores: pd.DataFrame, count: int, min_rounds: int = 5) -> pd.Series:
    """Ford minus GM by season, using only each make's best few drivers on average score."""
    average = scores.groupby(["Year", "Make", "Driver"])["Score"].agg(["mean", "size"])
    average = average.loc[average["size"] >= min_rounds, "mean"]
    top = average.groupby(["Year", "Make"]).apply(lambda s: s.nlargest(count).mean()).unstack()
    return top[FORD] - top[GM]


def within_season(scores: pd.DataFrame, year: int, first_round: int, min_rounds: int = 3) -> dict[str, float]:
    """How far Fords gained on GM cars from one round onwards, comparing each driver with themselves.

    Teams are the independent units, so each counts once.
    """
    now = scores[scores["Year"] == year]
    late = now["Round"] >= first_round
    keys = ["Make", "Team", "Driver"]
    before, after = (now[part].groupby(keys)["Score"].agg(["mean", "size"]) for part in (~late, late))
    both = before.join(after, lsuffix="Before", rsuffix="After", how="inner")
    both = both[(both["sizeBefore"] >= min_rounds) & (both["sizeAfter"] >= min_rounds)]
    teams = (both["meanAfter"] - both["meanBefore"]).groupby(["Make", "Team"]).mean()
    ford, gm = teams[FORD], teams[GM]
    first, second = ford.var() / len(ford), gm.var() / len(gm)
    error = np.sqrt(first + second)
    freedom = error**4 / (first**2 / (len(ford) - 1) + second**2 / (len(gm) - 1))  # Welch
    return {"Change": ford.mean() - gm.mean(), "Margin95": error * t_dist.ppf(0.975, freedom),
            "FordTeams": len(ford), "GMTeams": len(gm)}
