"""Formula 1 races as sequences, for a model that learns how a race unfolds.

A race is a table of laps by cars. For each car and lap there is one event (kept going,
went into the pits, or retired) and one lap time. `Field` holds the state of a race, or of
many simulated copies of it, and moves it on by a lap. Training and simulation both read
their inputs from `Field`, so the model never sees anything in training that it would not
have in a race.
"""

import sqlite3
from dataclasses import dataclass

import numpy as np
import pandas as pd

ON, PIT, OUT = 0, 1, 2
CARS = 24
FIRST_STOPS = 2011  # pit stops are recorded from this season
LAST_REFUELLING = 2009
FORM_RACES = 5
PACE_LAPS = 5
NO_CIRCUIT = 0

# A lap is described by how much longer it was than the field's, on a log scale. The steps are
# about a tenth of a second near zero and wider further out, up to a lap spent under a red flag.
_HALF = np.concatenate([np.arange(0, 0.02, 0.001), np.arange(0.02, 0.06, 0.004), np.arange(0.06, 0.15, 0.01),
                        np.arange(0.15, 0.45, 0.03), np.arange(0.45, 4.0, 0.25)])
EDGES = np.concatenate([-_HALF[:0:-1], _HALF])
BINS = len(EDGES) - 1

INPUTS = ["last_lap", "last_was_pit", "pace", "gap_ahead", "close_ahead", "gap_behind", "close_behind", "gap_leader",
          "place", "since_stop", "stops", "to_go", "share_done", "grid", "quali", "no_quali", "driver_form",
          "team_form", "cars_left", "refuelling", "year", "first_lap", "field_speed", "lap_length", "field_change"]
LATE_INPUTS = ["level", "level_close", "none_ahead"]  # known once the car ahead has finished the lap
MARKS = 3  # lap times that matter to a car: drawing level with the car ahead, its last lap, and its usual pace


@dataclass
class Race:
    race_id: int
    year: int
    name: str
    circuit: str
    drivers: list[str]     # in grid order
    teams: list[str]
    pole: float            # best qualifying lap, seconds
    quali: np.ndarray      # share slower than the best, NaN if there was no time
    driver_form: np.ndarray
    team_form: np.ndarray
    seconds: np.ndarray    # laps x cars, NaN where there is no lap
    event: np.ndarray      # laps x cars, -1 where nothing is to be predicted

    @property
    def laps(self) -> int:
        return len(self.seconds)


def _form(results: pd.DataFrame, by: str) -> pd.Series:
    """Average share of the field beaten in the last few races, before each race. 0.5 if new."""
    size = results.groupby("race_id")["position"].transform("max")
    beaten = 1 - (results["position"] - 1) / (size - 1)
    each = beaten.groupby([results["order"], results[by]]).mean().reset_index(name="beaten")
    each["form"] = each.groupby(by)["beaten"].transform(
        lambda x: x.shift().rolling(FORM_RACES, min_periods=1).mean())
    return results.merge(each[["order", by, "form"]], on=["order", by], how="left")["form"].fillna(0.5).set_axis(results.index)


def load(db: sqlite3.Connection, first: int = 1996, last: int = 2026) -> list[Race]:
    results = pd.read_sql("""SELECT x.*, r.year, r.round, r.name, r.circuit_id FROM results x JOIN races r USING (race_id)
                             WHERE session = 'race' AND year >= ? - 1 AND year <= ?""", db, params=(first, last))
    results["order"] = results["year"] * 100 + results["round"]
    results["driver_form"] = _form(results, "driver_id")
    results["team_form"] = _form(results, "constructor_id")
    quali = pd.read_sql("SELECT race_id, driver_id, q1, q2, q3 FROM qualifying", db)
    quali["best"] = quali[["q1", "q2", "q3"]].min(axis=1)
    best = quali.set_index(["race_id", "driver_id"])["best"]
    laps = pd.read_sql("SELECT race_id, driver_id, lap, seconds FROM lap_times", db).groupby("race_id")
    stops = pd.read_sql("SELECT race_id, driver_id, lap FROM pit_stops", db).groupby("race_id")
    races = []
    for (_, race_id), entry in results[results["year"] >= first].groupby(["order", "race_id"]):
        if race_id not in laps.groups:
            continue
        own = laps.get_group(race_id)
        entry = entry[(entry["laps"] > 0) | (entry["driver_id"].isin(own["driver_id"]))]
        entry = entry.assign(start=entry["grid"].where(entry["grid"] > 0, 99)).sort_values(["start", "position"])
        drivers = entry["driver_id"].tolist()
        if len(drivers) > CARS:
            raise ValueError(f"More than {CARS} cars in race {race_id}")
        table = own.pivot(index="lap", columns="driver_id", values="seconds").reindex(columns=drivers)
        table = table.reindex(range(1, int(table.index.max()) + 1)).to_numpy()
        # A few cars have a gap in their laps: keep them only up to it.
        table = np.where(np.cumsum(np.isnan(table), axis=0) > 0, np.nan, table)
        event = np.where(np.isnan(table), -1, ON)
        year = int(entry["year"].iloc[0])
        if race_id in stops.groups:
            place = {d: i for i, d in enumerate(drivers)}
            for d, lap in stops.get_group(race_id)[["driver_id", "lap"]].itertuples(index=False):
                if d in place and lap <= len(table) and event[lap - 1, place[d]] == ON:
                    event[lap - 1, place[d]] = PIT
        done = (~np.isnan(table)).sum(axis=0)
        lapped = entry["status"].str.match(r"Finished|\+\d+ Lap|Lapped").to_numpy()
        for c in np.flatnonzero(~lapped):
            if done[c] < len(table):
                event[done[c], c] = OUT
        pole = best.reindex([(race_id, d) for d in drivers]).to_numpy(dtype=float)
        fastest = np.nanmin(pole) if np.isfinite(pole).any() else np.nan
        middle = np.nanmedian(table)
        if not 0.75 * middle < fastest < 1.3 * middle:  # early seasons are missing many times
            fastest, pole = middle / 1.05, np.full(len(drivers), np.nan)
        races.append(Race(race_id, year, entry["name"].iloc[0], entry["circuit_id"].iloc[0], drivers,
                          entry["constructor_id"].tolist(), float(fastest), pole / fastest - 1,
                          entry["driver_form"].to_numpy(), entry["team_form"].to_numpy(), table, event))
    return races


class Field:
    """The state of `copies` copies of a race before the next lap. Cars keep their column."""

    def __init__(self, race: Race, copies: int = 1, last_year: int = 2024):
        n = len(race.drivers)
        self.race, self.copies, self.n, self.lap = race, copies, n, 0
        self.running = np.zeros((copies, CARS), bool)
        self.running[:, :n] = True
        self.total = np.zeros((copies, CARS))          # race time so far
        self.total[:, :n] = np.arange(n) * 1e-3        # so that the grid gives the first order
        self.last = np.zeros((copies, CARS))           # last lap against the field
        self.pitted = np.zeros((copies, CARS), bool)
        self.recent = np.full((copies, CARS, PACE_LAPS), np.nan)
        self.stops = np.zeros((copies, CARS))
        self.since = np.zeros((copies, CARS))
        self.usual = np.full(copies, race.pole * 1.08)  # the field's last lap, seconds
        self.before = self.usual.copy()
        pad = lambda x, fill: np.concatenate([np.asarray(x, float), np.full(CARS - n, fill)])
        quali = pad(race.quali, np.nan)
        self.fixed = {
            "grid": np.arange(CARS) / 20, "quali": np.clip(np.nan_to_num(quali, nan=0.03), 0, 0.08) * 25,
            "no_quali": np.isnan(quali).astype(float), "driver_form": pad(race.driver_form, 0.5),
            "team_form": pad(race.team_form, 0.5), "refuelling": np.full(CARS, float(race.year <= LAST_REFUELLING)),
            "year": np.full(CARS, (min(race.year, last_year) - 2010) / 10),
            "lap_length": np.full(CARS, np.log(race.pole / 85) * 3)}

    def order(self) -> np.ndarray:
        """Columns from first to last. Cars that have stopped come at the end."""
        return np.argsort(np.where(self.running, self.total, np.inf), axis=1, kind="stable")

    def inputs(self) -> np.ndarray:
        """copies x cars x INPUTS, all known before the lap starts."""
        order = self.order()
        times = np.take_along_axis(np.where(self.running, self.total, np.nan), order, 1)
        ahead = np.diff(times, axis=1, prepend=np.nan)
        behind = np.concatenate([ahead[:, 1:], np.full((self.copies, 1), np.nan)], axis=1)
        place = np.argsort(order, axis=1)
        back = lambda x: np.nan_to_num(np.take_along_axis(x, place, 1), nan=60.0)
        ahead, behind = back(ahead), back(behind)
        leader = back(times - times[:, :1])
        laps, start = self.race.laps, self.lap == 0
        if start:
            ahead = behind = leader = np.zeros_like(ahead)
        with np.errstate(all="ignore"):
            counts = np.isfinite(self.recent).sum(-1)
            pace = np.where(counts > 0, np.nansum(self.recent, -1) / np.maximum(counts, 1), 0)
        full = lambda x: np.broadcast_to(np.asarray(x, float).reshape(-1, 1) if np.ndim(x) else x, ahead.shape)
        known = {
            "last_lap": np.clip(self.last, -0.5, 0.5) * 10, "last_was_pit": self.pitted, "pace": np.clip(pace, -0.05, 0.05) * 50,
            "gap_ahead": np.log1p(ahead), "close_ahead": np.exp(-ahead), "gap_behind": np.log1p(behind),
            "close_behind": np.exp(-behind), "gap_leader": np.log1p(leader) / 2, "place": place / 20,
            "since_stop": self.since / 25, "stops": self.stops / 2, "to_go": full((laps - self.lap) / 60),
            "share_done": full(self.lap / laps), "cars_left": full(self.running.sum(1) / 20), "first_lap": full(float(start)),
            "field_speed": full(np.clip(np.log(self.usual / self.race.pole), -0.3, 1) * 5),
            "field_change": full(np.clip(np.log(self.usual / self.before), -1, 1) * 5),
            **{k: np.broadcast_to(v, ahead.shape) for k, v in self.fixed.items()}}
        return np.stack([known[k] for k in INPUTS], axis=-1).astype(np.float32)

    def usual_now(self, done: np.ndarray) -> np.ndarray:
        """The lap to compare the next car with: the median of the last five cars to go by, or the field's last lap.

        `done` has the lap times of cars already through this lap, in order, NaN for stops and retirements.
        """
        out = self.usual.copy()
        for i, row in enumerate(done):
            seen = row[np.isfinite(row)][-5:]
            if len(seen):
                out[i] = np.median(seen)
        return out

    def marks(self, column: np.ndarray, front: np.ndarray, usual: np.ndarray) -> np.ndarray:
        """copies x MARKS, as laps against the field on a log scale. NaN if there is no car ahead."""
        rows = np.arange(self.copies)
        needed = (front - self.total[rows, column]) / usual
        with np.errstate(all="ignore"):
            level = np.where(needed > 0.05, np.log(needed), np.nan)
            recent = self.recent[rows, column]
            counts = np.isfinite(recent).sum(-1)
            pace = np.where(counts > 0, np.nansum(recent, -1) / np.maximum(counts, 1), 0)
        return np.stack([level, self.last[rows, column], pace], axis=-1).astype(np.float32)

    def late(self, column: np.ndarray, front: np.ndarray, usual: np.ndarray) -> np.ndarray:
        """copies x LATE_INPUTS. `front` is the race time of the car ahead after this lap, NaN if there is none."""
        rows = np.arange(self.copies)
        needed = front - self.total[rows, column]  # the lap that would draw level
        none = ~np.isfinite(needed)
        level = np.where(none, 0, np.where(none, 1, needed) / usual - 1)
        return np.stack([np.clip(level, -0.5, 0.5) * 4, np.clip(level, -0.03, 0.03) * 50, none], axis=-1).astype(np.float32)

    def advance(self, seconds: np.ndarray, event: np.ndarray) -> None:
        """Move on a lap. Cars with no lap time stop here."""
        went = self.running & np.isfinite(seconds)
        clean = np.where(went & (event != PIT), seconds, np.nan)
        for i in range(self.copies):
            seen = clean[i][np.isfinite(clean[i])]
            self.before[i] = self.usual[i]
            if len(seen):
                self.usual[i] = np.median(seen)
        against = np.where(went, np.log(np.where(went, seconds, 1) / self.usual[:, None]), 0)
        self.last = against
        usable = went & (event != PIT) & ~self.pitted & (np.abs(against) < 0.05)
        shifted = np.concatenate([self.recent[..., 1:], against[..., None]], axis=-1)
        self.recent = np.where(usable[..., None], shifted, self.recent)
        self.pitted = went & (event == PIT)
        self.stops += self.pitted
        self.since = np.where(self.pitted, 0, self.since + 1)
        if self.lap == 0:
            self.total[:] = 0
        self.total = np.where(went, self.total + np.where(went, seconds, 0), self.total)
        self.running = went
        self.lap += 1


def inside(level: np.ndarray) -> np.ndarray:
    """The lap that would draw level, kept within the range that lap times are described in."""
    return np.clip(level, EDGES[0] + 1e-4, EDGES[-1] - 1e-4)


def to_bin(ratio: np.ndarray) -> np.ndarray:
    return np.clip(np.searchsorted(EDGES, ratio, side="right") - 1, 0, BINS - 1)


def sequence(race: Race, last_year: int = 2024) -> dict[str, np.ndarray]:
    """One race as model inputs and targets. Within a lap, cars come in running order.

    x: laps x cars x INPUTS, by column. order: laps x cars. The rest are laps x cars in
    running order: event, bin and passed (-1 where unknown), late, marks, and what each car did (`did`).
    """
    field, laps = Field(race, last_year=last_year), race.laps
    out = {"x": np.zeros((laps, CARS, len(INPUTS)), np.float32), "order": np.zeros((laps, CARS), np.int64),
           "alive": np.zeros((laps, CARS), bool), "event": np.full((laps, CARS), -1), "bin": np.full((laps, CARS), -1),
           "late": np.zeros((laps, CARS, len(LATE_INPUTS)), np.float32), "did": np.zeros((laps, CARS, 2), np.float32),
           "marks": np.full((laps, CARS, MARKS), np.nan, np.float32),
           "passed": np.full((laps, CARS), -1)}
    for t in range(laps):
        seconds, event = np.full(CARS, np.nan), np.full(CARS, -1)
        seconds[:field.n], event[:field.n] = race.seconds[t], race.event[t]
        order = field.order()
        out["x"][t], out["order"][t], out["alive"][t] = field.inputs()[0], order[0], field.running[0]
        done, front = np.full((1, CARS), np.nan), np.array([np.nan])
        for i, c in enumerate(order[0]):
            if not field.running[0, c]:
                break
            usual = field.usual_now(done[:, :i])
            out["late"][t, i] = field.late(np.array([c]), front, usual)[0]
            out["marks"][t, i] = field.marks(np.array([c]), front, usual)[0]
            out["event"][t, i] = event[c]
            if np.isfinite(seconds[c]):
                ratio = np.log(seconds[c] / usual[0])
                level = float(inside(out["marks"][t, i, 0]))
                out["bin"][t, i] = to_bin(ratio)
                if np.isfinite(level):
                    out["passed"][t, i] = ratio < level
                out["did"][t, i] = np.clip(ratio, -0.5, 1) * 10, np.clip(np.log(seconds[c] / field.usual[0]), -0.5, 1) * 5
                front[0] = (field.total[0, c] if t else 0) + seconds[c]
                if event[c] != PIT:
                    done[0, i] = seconds[c]
        field.advance(seconds[None], event[None])
    return out
