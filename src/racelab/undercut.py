"""Pit stop exchanges: what a car gains by stopping before a rival.

An exchange is two cars close together on track where one stops and the other
answers a few laps later. If the first to stop was behind, it is an undercut
attempt. If it was ahead, the car behind stayed out longer, an overcut attempt.

    gain       seconds the first to stop took out of the rival, from the lap
               before its stop to the lap after the rival's out lap
    tyre gain  the same with both cars given equal time in the pit lane, so a
               slow stop does not look like a failed undercut
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf

from racelab.tyres import DRY

MAX_GAP = 3.5  # seconds between the cars before the first stop
MAX_WAIT = 5  # laps the rival may take to answer
TROUBLE = 10.0  # seconds lost on the in and out laps, beyond the usual, that mean something went wrong
TRAFFIC_GAP = 2.0  # a car this close ahead after the out lap holds the car up


def crossing_times(laps: pd.DataFrame) -> pd.DataFrame:
    """When each driver ended each lap: one row per lap, one column per driver."""
    laps = laps.sort_values(["Driver", "LapNumber"])
    following = laps.groupby("Driver")[["LapNumber", "Time", "LapTime"]].shift(-1)
    begins = (following["Time"] - following["LapTime"]).where(following["LapNumber"] == laps["LapNumber"] + 1)
    return laps.assign(Time=laps["Time"].fillna(begins)).pivot(
        index="LapNumber", columns="Driver", values="Time")


def troubled_stops(laps: pd.DataFrame, lane: pd.Series) -> set[tuple[str, int]]:
    """Stops whose in and out laps were far slower than usual, leaving pit lane time aside.

    These are punctures, damage and off-track trips, not tyre strategy.
    """
    laps = laps.sort_values(["Driver", "LapNumber"])
    out_lap = laps.groupby("Driver")["LapTime"].shift(-1)
    stops = laps.assign(Pair=laps["LapTime"] + out_lap)[laps["NewTyres"] & laps["Green"]]
    keys = list(zip(stops["Driver"], stops["LapNumber"]))
    driving = pd.Series(stops["Pair"].to_numpy() - lane.reindex(keys).to_numpy(dtype=float), index=keys)
    return set(driving.index[driving > driving.median() + TROUBLE])


def exchanges(laps: pd.DataFrame, lane: pd.Series, penalties: pd.Series) -> pd.DataFrame:
    """Every exchange in one race, for the nearest rival on each side of a stop.

    `lane` is the time in the pit lane and `penalties` the time penalties served
    there, both indexed by driver and lap. Only stops under green, onto dry tyres, with every lap in between also green, count.
    """
    # Stints in the source sometimes overlap by a lap.
    laps = laps.drop_duplicates(["Driver", "LapNumber"], keep="last")
    ends = crossing_times(laps)
    trouble = troubled_stops(laps, lane)
    table = laps.set_index(["Driver", "LapNumber"]).sort_index()
    stops = {d: sorted(rows["LapNumber"]) for d, rows in laps[laps["NewTyres"]].groupby("Driver")}
    green = laps.pivot(index="LapNumber", columns="Driver", values="Green").eq(True)

    found = []
    for first, first_stops in stops.items():
        for lap in first_stops:
            before = lap - 1
            if before < 2 or before not in ends.index or pd.isna(ends.at[before, first]):
                continue
            # A car that stopped on the lap before has a gap distorted by its pit entry.
            level = ends.loc[before].drop([d for d in stops if before in stops[d]], errors="ignore")
            behind_by = ends.at[before, first] - level.drop(first, errors="ignore")
            for near in (behind_by[behind_by > 0], -behind_by[behind_by <= 0]):
                if near.empty or near.min() > MAX_GAP:
                    continue
                rival, gap = near.idxmin(), behind_by[near.idxmin()]
                answer = next((s for s in stops.get(rival, []) if s >= lap), None)
                if answer is None or not 1 <= answer - lap <= MAX_WAIT:
                    continue
                if (first, lap) in trouble or (rival, answer) in trouble:
                    continue
                after = answer + 1
                if any(lap < s <= after for s in first_stops) or after + 1 > ends.index.max():
                    continue
                span = range(before, after + 1)
                if not all(n in green.index and green.at[n, d] for n in span for d in (first, rival)):
                    continue
                keys = [(first, before), (first, lap + 1), (rival, lap), (rival, after)]
                if any(k not in table.index for k in keys):
                    continue
                old, new, rival_old, rival_new = (table.loc[k] for k in keys)
                if not {old["Compound"], new["Compound"], rival_old["Compound"],
                        rival_new["Compound"]} <= set(DRY):
                    continue
                exit_gap = ends.at[lap + 1, first] - ends.loc[lap + 1].drop([first, rival])
                exit_gap = exit_gap[exit_gap > 0].min()
                found.append({
                    "First": first, "Rival": rival, "Lap": lap, "Wait": answer - lap,
                    "GapBefore": gap, "GapAfter": ends.at[after, first] - ends.at[after, rival],
                    "Lane": lane.get((first, lap), np.nan), "RivalLane": lane.get((rival, answer), np.nan),
                    "Penalty": penalties.get((first, lap), 0), "RivalPenalty": penalties.get((rival, answer), 0),
                    "OldCompound": old["Compound"], "OldAge": old["TyreLife"],
                    "NewCompound": new["Compound"], "NewAge": new["TyreLife"] - 1,
                    "RivalCompound": rival_old["Compound"], "RivalAge": rival_old["TyreLife"],
                    "RivalNew": rival_new["Compound"], "Traffic": bool(exit_gap < TRAFFIC_GAP),
                    "LapTime": laps["LapTime"].median(),
                })
    if not found:
        return pd.DataFrame()
    table = pd.DataFrame(found)
    table["Undercut"] = table["GapBefore"] > 0
    table["Gain"] = table["GapBefore"] - table["GapAfter"]
    table["StopGain"] = table["RivalLane"] - table["Lane"]
    table["TyreGain"] = table["Gain"] - table["StopGain"]
    table["Worked"] = table["Undercut"] & (table["GapAfter"] < 0)
    # Penalties are announced before the stop, so the team can count them in the gap to make up.
    table["Needed"] = table["GapBefore"] + table["Penalty"] - table["RivalPenalty"]
    return table


@dataclass(frozen=True)
class UndercutModel:
    """Tyre gain as a straight line in the laps the rival waits, and the chance of an undercut working."""

    start: float
    per_lap: float
    per_lap_error: float
    weights: tuple[float, float, float]  # logistic regression: constant, gap and wait
    weights_before: tuple[float, float]  # the same before the rival answers: constant and gap

    def tyre_gain(self, wait):
        return self.start + self.per_lap * wait

    def chance(self, gap, wait=None):
        """Chance that the car behind comes out ahead, given the gap it has to make up.

        Without a wait, this is the chance before anyone knows when the rival will
        stop, given that it does so within a few laps.
        """
        if wait is None:
            constant, by_gap = self.weights_before
            return 1 / (1 + np.exp(-(constant + by_gap * gap)))
        constant, by_gap, by_wait = self.weights
        return 1 / (1 + np.exp(-(constant + by_gap * gap + by_wait * wait)))


def fit_model(table: pd.DataFrame) -> UndercutModel:
    """Fit past exchanges with a known tyre gain.

    The gain uses every exchange, and Huber loss limits the pull of odd races. Tyre
    age, compounds, traffic and circuit were tried on 2023 and 2024 races. None
    predicted unseen races better than the wait alone. The chance uses undercut
    attempts only, because teams choose which gaps to try. Attempts where a penalty
    was served are left out of it, as they say more about the penalty.
    """
    result = smf.rlm("TyreGain ~ Wait", table, M=sm.robust.norms.HuberT()).fit()
    tries = table[table["Undercut"] & table["Penalty"].eq(0) & table["RivalPenalty"].eq(0)]

    def logistic(columns: list[str]) -> tuple[float, ...]:
        fit = sm.Logit(tries["Worked"].astype(float), sm.add_constant(tries[columns].astype(float))).fit(disp=0)
        return tuple(map(float, fit.params))

    return UndercutModel(float(result.params["Intercept"]), float(result.params["Wait"]),
                         float(result.bse["Wait"]), logistic(["GapBefore", "Wait"]), logistic(["GapBefore"]))
