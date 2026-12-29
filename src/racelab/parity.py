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


def fit(scores: pd.DataFrame, spread: dict[str, float] | None = None) -> Parity:
    """Estimate the spreads by restricted maximum likelihood, then every effect."""
    x, names, q = _design(scores)
    y = scores["Score"].to_numpy()
    xx, xy, yy = x.T @ x, x.T @ y, y @ y
    parts = [*RANDOM, "Noise"]

    def solve(sd: dict[str, float]):
        noise = sd["Noise"] ** 2
        prior = np.array([sd[n[0]] ** 2 for n in names[:q]])
        lhs = xx / noise + np.diag(np.concatenate([1 / prior, np.zeros(len(names) - q)]))
        factor = cho_factor(lhs)
        mean = cho_solve(factor, xy / noise)
        loss = (yy / noise - (xy / noise) @ mean + 2 * np.log(np.diag(factor[0])).sum()
                + np.log(prior).sum() + len(y) * np.log(noise)) / 2
        return loss, factor, mean

    if spread is None:
        best = minimize(lambda s: solve(dict(zip(parts, np.exp(s))))[0], np.log([0.3, 0.2, 0.3, 0.2, 0.6]),
                        method="L-BFGS-B", bounds=[(np.log(0.01), np.log(3))] * len(parts))
        spread = {k: float(v) for k, v in zip(parts, np.exp(best.x))}
    _, factor, mean = solve(spread)
    return Parity(spread, names, mean, cho_solve(factor, np.eye(len(mean))))


def raw_gap(scores: pd.DataFrame, years: list[int]) -> float:
    """Ford's average score minus GM's, with no allowance for teams or drivers."""
    chosen = scores[scores["Year"].isin(years)]
    means = chosen.groupby(["Year", "Make"])["Score"].mean().unstack()
    return float((means[FORD] - means[GM]).mean())
