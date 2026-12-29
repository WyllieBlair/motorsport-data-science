"""Rate Supercars drivers as if they all had the same car, and test the ratings.

Uses the model in parity.py, which separates each driver from the team, the
team's season and the make of car. A driver's level is a lasting part plus form
that fades from one season to the next.
"""

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from racelab.parity import Parity, fit

MIN_ROUNDS = 5  # shared rounds for a pair of teammates to be tested


def weights(model: Parity, driver: str, year: int) -> np.ndarray:
    """Weights that pick out a driver's level in a season, which may be one still to come."""
    chosen = model.pick("Driver", driver)
    raced = [n[2] for n in model.names if n[0] == "Form" and n[1] == driver and n[2] <= year]
    if raced:
        chosen = chosen + model.spread["Carry"] ** (year - max(raced)) * model.pick("Form", driver, max(raced))
    return chosen


def rate(model: Parity, drivers: list[str], year: int) -> pd.DataFrame:
    """Each driver's score against the average of the group, in the same car."""
    each = np.array([weights(model, d, year) for d in drivers])
    each = each - each.mean(axis=0)
    error = np.sqrt(np.einsum("ij,jk,ik->i", each, model.cov, each))
    return pd.DataFrame({"Driver": drivers, "Rating": each @ model.mean, "Error": error})


def teammate_gaps(scores: pd.DataFrame) -> pd.DataFrame:
    """The average gap between every pair of teammates, over the rounds that both finished."""
    pairs = scores.merge(scores, on=["Year", "Round", "Team"], suffixes=("A", "B"))
    pairs = pairs[pairs["DriverA"] < pairs["DriverB"]].assign(Gap=lambda p: p["ScoreA"] - p["ScoreB"])
    table = pairs.groupby(["Year", "Team", "DriverA", "DriverB"])["Gap"].agg(["mean", "size"]).reset_index()
    table.columns = ["Year", "Team", "A", "B", "Gap", "Rounds"]
    return table[table["Rounds"] >= MIN_ROUNDS].reset_index(drop=True)


def _test_season(job: tuple[pd.DataFrame, int]) -> list[dict]:
    scores, year = job
    model, gaps = fit(scores[scores["Year"] < year], carry_over=True), teammate_gaps(scores[scores["Year"] == year])
    last = scores[scores["Year"] == year - 1].groupby("Driver")["Score"].mean()
    s, rows = model.spread, []
    for pair in gaps.itertuples():
        if pair.A not in last.index or pair.B not in last.index:
            continue
        chosen = weights(model, pair.A, year) - weights(model, pair.B, year)
        new_form = 2 * s["Form"] ** 2 * (1 - s["Carry"] ** 2)
        error = np.sqrt(chosen @ model.cov @ chosen + new_form + 2 * s["Noise"] ** 2 / pair.Rounds)
        rows.append({"Year": year, "Team": pair.Team, "A": pair.A, "B": pair.B, "Actual": pair.Gap,
                     "Predicted": chosen @ model.mean, "Spread": error, "LastYear": last[pair.A] - last[pair.B]})
    return rows


def validate(scores: pd.DataFrame, first_test: int) -> pd.DataFrame:
    """Predict each season's teammate gaps from earlier seasons only.

    Tests pairs who both raced the year before, so that last year's average score can predict too.
    """
    jobs = [(scores, year) for year in range(first_test, int(scores["Year"].max()) + 1)]
    with ProcessPoolExecutor() as pool:
        return pd.DataFrame([row for rows in pool.map(_test_season, jobs) for row in rows])


def with_retirements(starters: pd.DataFrame) -> pd.DataFrame:
    """Place every car that did not finish behind all those that did, sharing the last places."""
    return starters.assign(Place=starters["Place"].fillna(len(starters)))


def retirement_rates(starters: pd.DataFrame, min_races: int = 15) -> pd.DataFrame:
    """Share of races not finished by each driver in each season, and how far that is from the season's average."""
    out = starters.assign(Rate=starters["Place"].isna())
    table = out.groupby(["Year", "Driver"]).agg(Rate=("Rate", "mean"), Races=("Rate", "size"),
                                                Team=("Team", "last")).reset_index()
    table["AboveAverage"] = table["Rate"] - table["Year"].map(out.groupby("Year")["Rate"].mean())
    return table[table["Races"] >= min_races].reset_index(drop=True)


def repeats(rates: pd.DataFrame) -> pd.DataFrame:
    """How closely a driver's retirement rate follows the season before, for those who stayed and those who moved."""
    pairs = rates.assign(Year=rates["Year"] + 1).merge(rates, on=["Year", "Driver"], suffixes=("Before", ""))
    stayed = pairs["TeamBefore"] == pairs["Team"]
    rows = []
    for name, chosen in (("Same team", pairs[stayed]), ("New team", pairs[~stayed])):
        link = chosen["AboveAverageBefore"].corr(chosen["AboveAverage"])
        margin = 1.96 / np.sqrt(len(chosen) - 3)  # on Fisher's scale
        rows.append({"Drivers": name, "Pairs": len(chosen), "Correlation": link,
                     "Low": np.tanh(np.arctanh(link) - margin), "High": np.tanh(np.arctanh(link) + margin)})
    return pd.DataFrame(rows)
