"""How likely a safety car is, by circuit and by part of the race.

Deployments are treated as random arrivals at a rate per lap. Lap 1 has its own
chance, because the field is closest together. After that each circuit's rate is
pulled towards the average, by an amount learned from how much circuits differ.
"""

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import gamma, nbinom

from racelab.jolpica import download
from racelab.openf1 import get

KINDS = ("Safety car", "Virtual safety car")
RECENT_LAPS = 5
RECORD = Path(__file__).parents[2] / "data" / "safety-cars.csv"
# Every full safety car since 1973, CC BY-NC-SA 4.0. Its race names are Jolpica's.
RECORD_URL = "https://huggingface.co/datasets/tracinginsights/RaceData/resolve/main/data/safety_cars.csv"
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


def record() -> pd.DataFrame:
    if not RECORD.exists():
        body = download(RECORD_URL)
        RECORD.parent.mkdir(parents=True, exist_ok=True)
        RECORD.write_bytes(body)
    return pd.read_csv(RECORD)


def history(db: sqlite3.Connection, first: int, last: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The same tables as load, for full safety cars only, from a longer record.

    Each deployment also has the lap it ended. Races that started behind the
    safety car in the rain are kept, but that start does not count as a deployment.
    """
    races = pd.read_sql(
        """SELECT r.race_id AS Race, r.year AS Year, r.circuit_id AS Circuit, c.name AS CircuitName,
                  r.year || ' ' || r.name AS Name, MAX(x.laps) AS Laps
           FROM races r JOIN results x USING (race_id) JOIN circuits c USING (circuit_id)
           WHERE x.session = 'race' AND r.year BETWEEN ? AND ? GROUP BY r.race_id""", db, params=(first, last))
    found = record().rename(columns={"Race": "Name", "Deployed": "Lap", "Retreated": "End"})
    found = found[found["Name"].str[:4].astype(int).between(first, last)]
    if unknown := set(found["Name"]) - set(races["Name"]):
        raise ValueError(f"No such race: {sorted(unknown)}")
    wet_start = (found["Lap"] == 1) & found["Cause"].str.contains("Rain")
    events = found[~wet_start].merge(races[["Name", "Race", "Laps"]], on="Name")
    # A missing end means that the race finished behind the safety car.
    events["End"] = pd.to_numeric(events["End"], errors="coerce").fillna(events["Laps"] + 1).astype(int)
    return races, events[["Race", "Lap", "End"]]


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


def seasons_apart(races: pd.DataFrame, first_test: int | None):
    """Each season with the races used to predict it: earlier ones, or all others if no first test is given."""
    for year in sorted(races["Year"].unique()):
        if first_test is None:
            yield races[races["Year"] != year], races[races["Year"] == year]
        elif year >= first_test:
            yield races[races["Year"] < year], races[races["Year"] == year]


def validate(races: pd.DataFrame, events: pd.DataFrame, first_test: int | None = None) -> pd.DataFrame:
    """Predict each season from the others, or only from earlier ones."""
    rows = []
    for train, test in seasons_apart(races, first_test):
        model, seen = fit(train, events), events[events["Race"].isin(train["Race"])]
        for race in test.itertuples():
            everywhere, here = baselines(train, seen, race.Circuit)
            rows.append({"Year": race.Year, "Circuit": race.Circuit,
                         "Happened": int((events["Race"] == race.Race).any()),
                         "Model": model.in_race(race.Circuit, race.Laps),
                         "Same everywhere": everywhere, "This circuit only": here})
    return pd.DataFrame(rows)


def log_loss(happened, chance) -> np.ndarray:
    return -np.log(np.where(happened == 1, chance, 1 - chance))


def restart_table(races: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """One row per racing lap after the first: was there a deployment, and was there a recent restart?

    Laps behind the safety car are left out, because it cannot be called again.
    """
    rows = []
    for race in races.itertuples():
        own = events[events["Race"] == race.Race]
        laps = np.arange(2, race.Laps + 1)
        start, end = own["Lap"].to_numpy(), own["End"].to_numpy()
        behind = ((laps[:, None] > start) & (laps[:, None] < end)).any(axis=1)
        since = laps[:, None] - end
        rows.append(pd.DataFrame({
            "Race": race.Race, "Year": race.Year, "Lap": laps, "Hit": np.isin(laps, start),
            "Recent": ((since >= 0) & (since < RECENT_LAPS)).any(axis=1),
        })[~behind])
    return pd.concat(rows, ignore_index=True)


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


def restart_losses(laps: pd.DataFrame, first_test: int) -> pd.DataFrame:
    """Loss per race when every racing lap is predicted from earlier seasons, with and without restarts."""
    rows = []
    for year in range(first_test, int(laps["Year"].max()) + 1):
        train, test = laps[laps["Year"] < year], laps[laps["Year"] == year]
        rates = after_caution(train, draws=1)
        apart = np.where(test["Recent"], rates["Recent"], rates["Other"])
        rows.append(pd.DataFrame({"Race": test["Race"], "Alike": log_loss(test["Hit"], train["Hit"].mean()),
                                  "Restart separate": log_loss(test["Hit"], apart)}).groupby("Race").sum())
    return pd.concat(rows)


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
