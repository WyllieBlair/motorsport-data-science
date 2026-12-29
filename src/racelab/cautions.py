"""How likely a safety car is, by circuit and by part of the race.

Deployments are treated as random arrivals at a rate per lap. Lap 1 has its own
chance, because the field is closest together. After that each circuit's rate is
pulled towards the average, by an amount learned from how much circuits differ.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import gamma, nbinom

from racelab.openf1 import get

KINDS = ("Safety car", "Virtual safety car")
RECENT_LAPS = 5
NO_POOLING_LIMIT = 1e4  # a strength this high means circuits are treated as alike


def deployments(messages: pd.DataFrame) -> pd.DataFrame:
    """The lap and kind of each safety car, from race control messages."""
    text = messages["message"].astype(str).str.upper()
    deployed = text.str.contains("DEPLOYED") & text.str.contains("SAFETY CAR|VSC")
    virtual = text.str.contains("VIRTUAL|VSC")
    found = messages.loc[deployed, ["lap_number"]].rename(columns={"lap_number": "Lap"})
    found["Kind"] = np.where(virtual[deployed], KINDS[1], KINDS[0])
    return found.assign(Lap=found["Lap"].fillna(1).clip(lower=1).astype(int)).reset_index(drop=True)


def load(years: range) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One row per race run, and one per deployment."""
    races, events = [], []
    for year in years:
        sessions = get("sessions", year=year, session_name="Race")
        for row in sessions[~sessions["is_cancelled"].astype(bool)].itertuples():
            result = get("session_result", session_key=row.session_key)
            laps = int(result["number_of_laps"].max())
            races.append({"Race": row.session_key, "Year": year, "Circuit": row.circuit_short_name,
                          "Laps": laps})
            found = deployments(get("race_control", session_key=row.session_key))
            events.append(found.assign(Race=row.session_key, Lap=found["Lap"].clip(upper=laps)))
    return pd.DataFrame(races), pd.concat(events, ignore_index=True)


@dataclass(frozen=True)
class CautionModel:
    first_lap: float  # chance of a deployment on lap 1
    rate: float  # average deployments per lap after lap 1
    strength: float  # how many laps of evidence the average is worth
    counts: dict[str, tuple[float, float]]  # deployments and laps seen, by circuit

    def posterior(self, circuit: str) -> tuple[float, float]:
        """Gamma shape and rate for the circuit's deployments per lap."""
        events, laps = self.counts.get(circuit, (0, 0))
        return self.rate * self.strength + events, self.strength + laps

    def per_lap(self, circuit: str) -> float:
        shape, rate = self.posterior(circuit)
        return shape / rate

    def in_race(self, circuit: str, laps: int) -> float:
        """Chance of at least one deployment, allowing for doubt about the rate."""
        shape, rate = self.posterior(circuit)
        return 1 - (1 - self.first_lap) * (rate / (rate + laps - 1)) ** shape

    def interval(self, circuit: str, laps: int, level: float = 0.8) -> tuple[float, float]:
        """Range for the circuit's true chance of at least one in a race."""
        shape, rate = self.posterior(circuit)
        ends = gamma.ppf([(1 - level) / 2, (1 + level) / 2], shape, scale=1 / rate)
        low, high = 1 - (1 - self.first_lap) * np.exp(-ends * (laps - 1))
        return float(low), float(high)


def fit(races: pd.DataFrame, events: pd.DataFrame) -> CautionModel:
    """Estimate the rates. Pass only the deployments of the kind wanted."""
    events = events[events["Race"].isin(races["Race"])]
    first = events.loc[events["Lap"] == 1, "Race"].nunique()
    later = events[events["Lap"] > 1].groupby("Race").size()
    table = races.assign(Later=races["Race"].map(later).fillna(0), Exposure=races["Laps"] - 1)
    circuits = table.groupby("Circuit")[["Later", "Exposure"]].sum()
    rate = circuits["Later"].sum() / circuits["Exposure"].sum()

    def loss(log_strength: float) -> float:
        strength = np.exp(log_strength)
        return -nbinom.logpmf(circuits["Later"], rate * strength,
                              strength / (strength + circuits["Exposure"])).sum()

    best = minimize_scalar(loss, bounds=(np.log(10), np.log(NO_POOLING_LIMIT)), method="bounded")
    return CautionModel(
        first_lap=(first + 0.5) / (len(races) + 1), rate=float(rate), strength=float(np.exp(best.x)),
        counts={c: (float(e), float(n)) for c, e, n in circuits.itertuples()},
    )


def baselines(races: pd.DataFrame, events: pd.DataFrame, circuit: str) -> tuple[float, float]:
    """Share of past races with a deployment: everywhere, and at this circuit alone."""
    had = races["Race"].isin(events["Race"])
    here = had[races["Circuit"] == circuit]
    # Half a race each way keeps a short record from giving a chance of 0 or 1.
    return float(had.mean()), float((here.sum() + 0.5) / (len(here) + 1))


def validate(races: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Predict each season from the others."""
    rows = []
    for year in sorted(races["Year"].unique()):
        train, test = races[races["Year"] != year], races[races["Year"] == year]
        model, seen = fit(train, events), events[events["Race"].isin(train["Race"])]
        for race in test.itertuples():
            everywhere, here = baselines(train, seen, race.Circuit)
            rows.append({"Year": year, "Circuit": race.Circuit,
                         "Happened": int((events["Race"] == race.Race).any()),
                         "Model": model.in_race(race.Circuit, race.Laps),
                         "Same everywhere": everywhere, "This circuit only": here})
    return pd.DataFrame(rows)


def log_loss(happened, chance) -> np.ndarray:
    return -np.log(np.where(happened == 1, chance, 1 - chance))



def lap_table(races: pd.DataFrame, events: pd.DataFrame, causes: pd.DataFrame) -> pd.DataFrame:
    """One row per lap after the first: was there a deployment, and was any caution just called?"""
    rows = []
    for race in races.itertuples():
        laps = np.arange(2, race.Laps + 1)
        since = laps[:, None] - causes.loc[causes["Race"] == race.Race, "Lap"].to_numpy()
        rows.append(pd.DataFrame({
            "Race": race.Race, "Year": race.Year, "Lap": laps,
            "Hit": np.isin(laps, events.loc[events["Race"] == race.Race, "Lap"]),
            "Recent": ((since > 0) & (since <= RECENT_LAPS)).any(axis=1),
        }))
    return pd.concat(rows, ignore_index=True)


def after_caution(laps: pd.DataFrame, draws: int = 2000, seed: int = 0) -> dict[str, float]:
    """Chance per lap soon after a caution and otherwise, with a 95% range for their ratio.

    The range comes from resampling whole races, since laps in one race are related.
    """
    counts = laps.groupby(["Race", "Recent"])["Hit"].agg(["sum", "size"]).unstack(fill_value=0)
    counts = counts.reindex(columns=pd.MultiIndex.from_product([["sum", "size"], [False, True]]), fill_value=0)
    table = counts.to_numpy(float)  # deployments then laps, each for other laps and recent laps
    other, recent = table[:, 0].sum() / table[:, 2].sum(), table[:, 1].sum() / table[:, 3].sum()
    picks = np.random.default_rng(seed).integers(len(table), size=(draws, len(table)))
    sums = table[picks].sum(axis=1)
    ratio = (sums[:, 1] / sums[:, 3]) / (sums[:, 0] / sums[:, 2])
    low, high = np.nanquantile(ratio, [0.025, 0.975])
    return {"Recent": recent, "Other": other, "Ratio": recent / other, "Low": low, "High": high,
            "RecentDeployments": int(table[:, 1].sum())}


def lap_losses(races: pd.DataFrame, events: pd.DataFrame, causes: pd.DataFrame) -> pd.DataFrame:
    """Predict every lap of each season from the others, adding one distinction at a time."""
    rows = []
    laps = lap_table(races, events, causes)
    for year in sorted(races["Year"].unique()):
        train, test = races[races["Year"] != year], races[races["Year"] == year]
        model, seen = fit(train, events), events[events["Race"].isin(train["Race"])]
        flat = len(seen.drop_duplicates()) / train["Laps"].sum()
        rates = after_caution(laps[laps["Year"] != year], draws=1)
        for race in test.itertuples():
            later = laps[laps["Race"] == race.Race]
            first = ((events["Race"] == race.Race) & (events["Lap"] == 1)).any()
            opening = log_loss(first, model.first_lap)
            rows.append({
                "Year": year, "Circuit": race.Circuit,
                "Every lap alike": log_loss(first, flat) + log_loss(later["Hit"], flat).sum(),
                "Lap 1 separate": opening + log_loss(later["Hit"], model.rate).sum(),
                "Recent caution separate": opening + log_loss(
                    later["Hit"], np.where(later["Recent"], rates["Recent"], rates["Other"])).sum(),
            })
    return pd.DataFrame(rows)
