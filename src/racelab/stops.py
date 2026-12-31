"""Will a car stop soon? What a pit wall knows after each lap, and models that learn from it.

One row is one car at the end of one lap. Its inputs use only laps that had been
finished, by any car, at that moment. The target is whether the car stops for
tyres on one of its next three laps.
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from racelab import openf1
from racelab.tyres import DRY
from racelab.undercut import crossing_times

AHEAD = 3  # laps ahead to predict
PIT_COST = 21.0  # seconds a normal stop costs, to count the places it would lose
WET_SHARE = 0.05  # a race with more of its laps on wet tyres than this is left out
GONE = 2.5  # a car silent for this many usual laps is out of the race

# Inputs in groups, so that each group's worth can be measured.
GROUPS = {
    "Own tyres": ["Age", "AgeShare", "Soft", "Medium", "Hard", "Changes", "NeedsOther"],
    "Laps left": ["Lap", "LapsLeft", "RaceShare", "AgeAtFlag"],
    "Safety car": ["SafetyCar", "VirtualSafetyCar", "CautionLaps"],
    "Cars nearby": ["Position", "GapAhead", "GapBehind", "AgeAhead", "AgeBehind", "PlacesLost", "ClearAfter"],
    "Rivals' stops": ["StopsLastLap", "StopsLast3", "ShareStopped", "MateStopped", "FreshBehind"],
    "Pace": ["RelativePace", "PaceTrend"],
}
INPUTS = [name for group in GROUPS.values() for name in group]
SIMPLE = ["AgeShare", "FirstStint", "RaceShare", "LapsLeft", "AgeAtFlag", "NeedsOther", "SafetyCar", "VirtualSafetyCar"]


def track_periods(messages: pd.DataFrame) -> list[tuple[str, float, float]]:
    """Safety cars (SC), virtual ones (VSC) and red flags (RED), with start and end times."""
    periods, kind_now, since = [], None, 0.0
    timed = messages.assign(Time=openf1.seconds(messages["date"]), Red=openf1.red_flags(messages))
    for row in timed.sort_values("Time").itertuples():
        text, kind = str(row.message).upper(), None
        if row.Red:
            kind = "RED"
        elif "DEPLOYED" in text and ("VIRTUAL SAFETY CAR" in text or "VSC" in text):
            kind = "VSC"
        elif "DEPLOYED" in text and "SAFETY CAR" in text:
            kind = "SC"
        over = "ENDING" in text or "IN THIS LAP" in text or (row.scope == "Track" and row.flag in ("GREEN", "CLEAR"))
        if (kind and kind != kind_now) or (over and not kind):
            if kind_now:
                periods.append((kind_now, since, row.Time))
            kind_now, since = kind, row.Time
    return periods + ([(kind_now, since, np.inf)] if kind_now else [])


def race_rows(laps: pd.DataFrame, periods: list[tuple[str, float, float]], teams: dict[str, str],
              forecast: bool = False) -> pd.DataFrame:
    """One row per car per lap of one race: the inputs, and `Stop`, the target.

    Rows just before a race is stopped can't be learned from or scored, so they are left out.
    A forecast can't know that is coming, so `forecast` keeps them.
    """
    laps = laps.drop_duplicates(["Driver", "LapNumber"], keep="last")
    ends = crossing_times(laps)
    ends = ends.reindex(range(1, int(ends.index.max()) + 1))
    names = list(ends.columns)

    def grid(column: str) -> np.ndarray:
        return laps.pivot(index="LapNumber", columns="Driver", values=column).reindex(ends.index).to_numpy()

    end = ends.to_numpy(dtype=float)
    age, stint, took = (grid(c).astype(float) for c in ("TyreLife", "Stint", "LapTime"))
    compound = grid("Compound")
    pit = grid("PitIn") == True  # noqa: E712  (missing laps are not stops)
    total = len(end)
    lap_of = np.arange(1, total + 1)[:, None]
    # New tyres show in the stint table a lap before the pit visit at some circuits, so the visits
    # come from openf1.race_laps. A car that never comes out again has retired, not stopped.
    fresh = np.zeros_like(pit)
    fresh[:-1] = stint[1:] > stint[:-1]
    changed = grid("NewTyres") == True  # noqa: E712
    changed &= lap_of < np.where(~np.isnan(stint), lap_of, 0).max(axis=0)
    sets = np.vstack([np.zeros(len(names), dtype=int), fresh.cumsum(axis=0)[:-1]])  # tyre changes before each lap

    rows = []
    for d, name in enumerate(names):
        mates = [i for i, other in enumerate(names) if i != d and teams.get(other) == teams.get(name)]
        last = np.flatnonzero(~np.isnan(end[:, d])).max(initial=-1)
        for n in range(min(last + 1, total - 1)):  # n is the lap's index, so the lap number is n + 1
            now = end[n, d]
            if np.isnan(now) or pit[n, d] or compound[n, d] not in DRY:
                continue
            window = slice(n + 1, n + 1 + AHEAD)
            until = np.nanmax(np.append(end[window, d], now))
            if any(kind == "RED" and start < (now if forecast else until) and stop > now for kind, start, stop in periods):
                continue  # tyres can be changed for free, which is not a pit stop

            seen = end <= now
            usual = np.nanmedian(np.where(seen, took, np.nan)) if n else 90.0
            latest = np.where(seen, lap_of, 0).max(axis=0) - 1  # index of each car's last finished lap
            racing = (latest >= 0) & (now - end[latest, range(len(names))] < GONE * usual)
            racing[d] = False
            both = np.minimum(latest, n)
            gaps = np.where(racing, end[both, range(len(names))] - end[both, d], np.nan)  # above zero is behind
            stops = changed & seen  # a stop is seen when the car reaches the pit lane's timing line
            recent = lap_of > latest + 1 - AHEAD
            stopped = (stops & recent).any(axis=0)
            behind, front = np.where(gaps > 0, gaps, np.inf), np.where(gaps <= 0, -gaps, np.inf)
            back, ahead = behind.argmin(), front.argmin()
            rival_age = np.where(stops[latest, range(len(names))], 0, age[latest, range(len(names))])

            used = {c for c in compound[: n + 1, d] if isinstance(c, str)}
            caution = next(((k, s) for k, s, e in periods if k != "RED" and s <= now < e), (None, now))
            own = took[: n + 1, d][sets[: n + 1, d] == sets[n, d]]
            field = took[latest[racing], np.flatnonzero(racing)]
            rows.append({
                "Driver": name, "Lap": n + 1, "Stop": bool(changed[window, d].any()),
                "NextLap": bool(changed[n + 1, d]),
                "Age": age[n, d], "Compound": compound[n, d],
                "Soft": compound[n, d] == "SOFT", "Medium": compound[n, d] == "MEDIUM", "Hard": compound[n, d] == "HARD",
                "Changes": sets[n, d], "NeedsOther": len(used) == 1,
                "LapsLeft": total - n - 1, "RaceShare": (n + 1) / total, "AgeAtFlag": age[n, d] + total - n - 1,
                "SafetyCar": caution[0] == "SC", "VirtualSafetyCar": caution[0] == "VSC",
                "CautionLaps": (now - caution[1]) / usual if caution[0] else -1,
                "CarAhead": names[ahead] if np.isfinite(front[ahead]) else None,
                "Position": 1 + np.isfinite(front).sum(),
                "GapAhead": front.min(), "GapBehind": behind.min(),
                "AgeAhead": rival_age[ahead] if np.isfinite(front[ahead]) else np.nan,
                "AgeBehind": rival_age[back] if np.isfinite(behind[back]) else np.nan,
                "PlacesLost": (behind < PIT_COST).sum(),
                "ClearAfter": np.min(behind[behind >= PIT_COST], initial=np.inf) - PIT_COST,
                "StopsLastLap": (stops & (lap_of > latest))[:, racing].any(axis=0).sum(),
                "StopsLast3": stopped[racing].sum(),
                "ShareStopped": stops.any(axis=0)[racing].mean() if racing.any() else np.nan,
                "MateStopped": any(stopped[m] for m in mates),
                "FreshBehind": (stopped & (behind < PIT_COST + 10)).sum(),
                "RelativePace": took[n, d] / np.nanmedian(field) - 1 if np.isfinite(field).any() else np.nan,
                "PaceTrend": took[n, d] - np.nanmedian(own) if n > 1 and np.isfinite(own).any() else np.nan,
            })
    table = pd.DataFrame(rows)
    # Gaps to nobody, or of over a minute, all mean the same.
    table[["GapAhead", "GapBehind", "ClearAfter"]] = table[["GapAhead", "GapBehind", "ClearAfter"]].clip(upper=60)
    table["FirstStint"] = table["Changes"].eq(0)
    return table


def wet_share(laps: pd.DataFrame) -> float:
    return float((~laps["Compound"].isin(DRY) & laps["Compound"].notna()).mean())


def season_rows(year: int) -> pd.DataFrame:
    """Every dry race of a season."""
    sessions = openf1.get("sessions", year=year, session_name="Race")
    if "is_cancelled" in sessions:
        sessions = sessions[~sessions["is_cancelled"].eq(True)]
    tables = []
    for session in sessions.itertuples():
        circuit, key = session.circuit_short_name, session.session_key
        try:
            laps = openf1.race_laps(year, circuit)
        except openf1.HTTPError as error:
            if error.code != 404:
                raise
            print(f"{year} {circuit}: no timing")
            continue
        if (wet := wet_share(laps)) > WET_SHARE:
            print(f"{year} {circuit}: left out, {wet:.0%} of laps on wet or unknown tyres")
            continue
        drivers = openf1.get("drivers", session_key=key)
        teams = dict(zip(drivers["name_acronym"], drivers["team_name"]))
        rows = race_rows(laps, track_periods(openf1.get("race_control", session_key=key)), teams)
        tables.append(rows.assign(Year=year, Circuit=circuit, Race=f"{year} {circuit}"))
    return pd.concat(tables, ignore_index=True)


def usual_stints(table: pd.DataFrame) -> pd.Series:
    """The typical age at which each compound is changed."""
    return table[table["NextLap"]].groupby("Compound")["Age"].median() + 1


def add_age_share(table: pd.DataFrame, usual: pd.Series) -> pd.DataFrame:
    return table.assign(AgeShare=table["Age"] / table["Compound"].map(usual).fillna(usual.median()))


class AgeRule:
    """The simple method: how often cars stopped at this tyre age, on this compound, in past races."""

    BANDS = np.arange(0, 80, 5)
    PRIOR = 50  # laps at the overall rate added to each band, so that thin ones are not extreme

    def fit(self, table: pd.DataFrame, stop: pd.Series) -> "AgeRule":
        self.overall = stop.mean()
        counts = stop.groupby([table["Compound"], np.digitize(table["Age"], self.BANDS)]).agg(["sum", "size"])
        self.chance = (counts["sum"] + self.PRIOR * self.overall) / (counts["size"] + self.PRIOR)
        return self

    def predict_proba(self, table: pd.DataFrame) -> np.ndarray:
        keys = pd.MultiIndex.from_arrays([table["Compound"], np.digitize(table["Age"], self.BANDS)])
        chance = self.chance.reindex(keys).fillna(self.overall).to_numpy()
        return np.column_stack([1 - chance, chance])


class Model:
    """A classifier on chosen inputs. Several seeds or kinds of learner are averaged."""

    def __init__(self, learners: list, inputs: list[str]):
        self.learners, self.inputs = learners, inputs

    def fit(self, table: pd.DataFrame, stop: pd.Series) -> "Model":
        for learner in self.learners:
            learner.fit(table[self.inputs].astype(float), stop)
        return self

    def predict_proba(self, table: pd.DataFrame) -> np.ndarray:
        return np.mean([learner.predict_proba(table[self.inputs].astype(float)) for learner in self.learners], axis=0)


def scaled(learner):
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), learner)


def trees(seeds: int = 5, **settings) -> list:
    """Gradient boosted trees: many small decision trees, each correcting the ones before."""
    settings = {"learning_rate": 0.03, "max_iter": 250, "max_leaf_nodes": 12, "min_samples_leaf": 200,
                "l2_regularization": 5.0, "max_features": 0.5, "early_stopping": False} | settings
    return [HistGradientBoostingClassifier(random_state=seed, **settings) for seed in range(seeds)]


def network(seeds: int = 5, **settings) -> list:
    settings = {"hidden_layer_sizes": (16,), "alpha": 1.0, "learning_rate_init": 0.002,
                "early_stopping": False, "max_iter": 25, "batch_size": 256} | settings
    return [scaled(MLPClassifier(random_state=seed, **settings)) for seed in range(seeds)]


def methods() -> dict:
    """From the simplest to the full model. Settings were chosen on 2023 and 2024 only."""
    return {
        "Tyre age rule": AgeRule(),
        "Simple regression": Model([scaled(LogisticRegression())], SIMPLE),
        "Regression, all inputs": Model([scaled(LogisticRegression(alpha=10.0))], INPUTS),
        "Machine learning": Model(trees() + network(), INPUTS),
    }


def log_loss(stop: pd.Series, chance: np.ndarray) -> np.ndarray:
    """The score of each row. Lower is better."""
    chance = np.clip(chance, 1e-4, 1 - 1e-4)
    return -np.where(stop, np.log(chance), np.log(1 - chance))


def caught(stop: pd.Series, chance: np.ndarray) -> float:
    """Share of stops flagged when a model may raise exactly as many alarms as there were stops."""
    order = np.argsort(-chance, kind="stable")[: int(stop.sum())]
    return float(stop.to_numpy()[order].mean())
