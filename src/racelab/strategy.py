"""Monte Carlo race simulator for comparing pit strategies.

Every simulated race runs the whole field lap by lap. Fuel burn affects all cars
alike, so it does not change the order and is left out.
"""

from dataclasses import dataclass, field
from itertools import combinations, pairwise, product

import numpy as np

FOLLOW = 0.6  # seconds a held-up car stays behind the car ahead
PASS_SPREAD = 0.25  # softness of the pace advantage needed to overtake
SAFETY_CAR_LAPS = 4
SAFETY_CAR_PIT_SHARE = 0.5  # cost of a stop under the safety car, against a normal one
SAFETY_CAR_WINDOW = 10  # bring a stop forward if it was due within this many laps


@dataclass(frozen=True)
class Strategy:
    compounds: tuple[str, ...]
    stops: tuple[int, ...]  # the lap at the end of which each stop is made

    def __str__(self) -> str:
        tyres = "-".join(c.title() for c in self.compounds)
        return f"{tyres}, stop on lap {' and '.join(map(str, self.stops))}"


@dataclass(frozen=True)
class RaceModel:
    laps: int
    drivers: tuple[str, ...]  # in grid order
    pace: np.ndarray  # expected seconds per lap slower than the quickest car
    pace_sd: float  # uncertainty in each driver's race pace
    lap_sd: float  # lap-to-lap variation
    offset: dict[str, float]  # new-tyre pace of each compound
    wear: dict[str, float]  # seconds lost per lap of tyre age
    max_stint: dict[str, int]
    pit_loss: float
    pit_sd: float
    pass_advantage: float  # pace advantage giving a 50% chance of passing each lap
    safety_car_rate: float  # chance per lap
    retirement_rate: float  # chance per car per lap
    pass_spread: float = PASS_SPREAD
    drop_rate: float = 0.0  # extra seconds lost per lap once a tyre is past its onset age
    drop_onset: dict[str, float] = field(default_factory=dict)  # compounds left out never drop


def clean_air_time(model: RaceModel, strategy: Strategy) -> float:
    """Expected time lost to tyres and stops with no other cars on track."""
    bounds = (0, *strategy.stops, model.laps)
    total = model.pit_loss * len(strategy.stops)
    for compound, start, end in zip(strategy.compounds, bounds, bounds[1:]):
        n = end - start
        total += n * model.offset[compound] + model.wear[compound] * n * (n + 1) / 2
        late = max(n - model.drop_onset.get(compound, np.inf), 0)
        total += model.drop_rate * late * (late + 1) / 2
    return total


def candidates(model: RaceModel, per_stop_count: int = 3) -> list[Strategy]:
    """The quickest clean-air plans with one, two and three stops.

    Plans use at least two compounds, as the rules require. Each choice of
    compounds appears once, with its best stop laps.
    """
    found = []
    for stops in (1, 2, 3):
        step = {1: 1, 2: 2, 3: 4}[stops]
        best: dict[tuple, tuple[float, Strategy]] = {}
        for laps in combinations(range(6, model.laps - 5, step), stops):
            bounds = (0, *laps, model.laps)
            lengths = [b - a for a, b in pairwise(bounds)]
            if min(lengths) < 6:
                continue
            for tyres in product(model.offset, repeat=stops + 1):
                if len(set(tyres)) < 2:
                    continue
                if any(n > model.max_stint[c] for n, c in zip(lengths, tyres)):
                    continue
                plan = Strategy(tyres, laps)
                key = tuple(sorted(tyres))
                time = clean_air_time(model, plan)
                if key not in best or time < best[key][0]:
                    best[key] = (time, plan)
        ranked = sorted(best.values(), key=lambda pair: pair[0])
        found += ranked[:per_stop_count]
    return [plan for _, plan in sorted(found, key=lambda pair: pair[0])]


def simulate(
    model: RaceModel, rivals: list[Strategy], runs: int, seed: int = 0,
    focus: tuple[str, Strategy] | None = None, passes: list | None = None,
) -> np.ndarray:
    """Finishing positions, shaped (runs, drivers).

    Each car draws a plan from `rivals`, with stop laps moved a little. `focus`
    fixes one driver's plan instead. The same seed gives the same luck whatever
    the focus plan, so differences between plans are not just noise. The average
    number of green-flag passes on each lap is added to `passes` if it is given.
    """
    rng = np.random.default_rng(seed)
    n = len(model.drivers)
    names = list(model.offset)
    offset = np.array([model.offset[c] for c in names])
    wear = np.array([model.wear[c] for c in names])
    onset = np.array([model.drop_onset.get(c, np.inf) for c in names])

    # Plans as arrays: tyres[plan, stint] and stops[plan, stint].
    plans = rivals + ([focus[1]] if focus else [])
    width = max(len(p.stops) for p in plans) + 1
    never = model.laps + 100
    tyres = np.array([[names.index(c) for c in p.compounds]
                      + [names.index(p.compounds[-1])] * (width - len(p.compounds)) for p in plans])
    stops = np.array([list(p.stops) + [never] * (width - len(p.stops)) for p in plans])

    choice = rng.integers(0, len(rivals), (runs, n))
    shift = rng.integers(-2, 3, (runs, n, width))
    if focus:
        column = model.drivers.index(focus[0])
        choice[:, column] = len(plans) - 1
        shift[:, column] = 0
    tyres, stops = tyres[choice], stops[choice]
    stops = np.where(stops < never, np.clip(stops + shift, 1, model.laps - 1), never)

    pace = model.pace + rng.normal(0, model.pace_sd, (runs, n))
    lasts = rng.geometric(max(model.retirement_rate, 1e-12), (runs, n))  # laps before retiring
    clock = np.arange(n) * 0.25 + rng.normal(0, 0.4, (runs, n))
    stint = np.zeros((runs, n), dtype=int)
    age = np.zeros((runs, n), dtype=int)
    safety = np.zeros(runs, dtype=int)  # safety car laps still to run
    row = np.arange(runs)
    grid = np.indices((runs, n))

    for lap in range(1, model.laps + 1):
        age += 1
        starts = rng.random(runs) < model.safety_car_rate
        safety = np.where((safety == 0) & starts & (lap > 1), SAFETY_CAR_LAPS, safety)
        slow = safety > 0
        running = lasts >= lap

        tyre = tyres[grid[0], grid[1], stint]
        speed = pace + offset[tyre] + wear[tyre] * age
        speed += model.drop_rate * np.maximum(age - onset[tyre], 0)
        due = stops[grid[0], grid[1], stint]
        window = np.where(safety == SAFETY_CAR_LAPS, SAFETY_CAR_WINDOW, 0)[:, None]
        pits = (due <= lap + window) & (due < never) & (lap < model.laps)
        loss = np.maximum(rng.normal(model.pit_loss, model.pit_sd, (runs, n)), 0.5 * model.pit_loss)
        loss *= np.where(slow, SAFETY_CAR_PIT_SHARE, 1.0)[:, None]
        noise = rng.normal(0, model.lap_sd, (runs, n))
        luck = rng.random((runs, n))

        order = np.argsort(np.where(running, clock, np.inf), axis=1)
        clock = clock + np.where(slow[:, None], 0.0, speed + noise) + pits * loss

        # Work back from the leader. A car that catches another must pass it or follow.
        ahead_time = np.full(runs, -np.inf)
        ahead_speed = np.full(runs, -np.inf)
        for place in range(n):
            car = order[:, place]
            time, own = clock[row, car], speed[row, car]
            racing = running[row, car] & ~pits[row, car]
            chance = 1 / (1 + np.exp(-(ahead_speed - own - model.pass_advantage) / model.pass_spread))
            stuck = racing & (time < ahead_time + FOLLOW) & (slow | (luck[row, car] > chance))
            time = np.where(stuck, ahead_time + FOLLOW, time)
            clock[row, car] = time
            behind = racing & (time > ahead_time)
            ahead_time = np.where(behind, time, ahead_time)
            ahead_speed = np.where(behind, own, ahead_speed)

        if passes is not None and lap > 1:
            clear = np.take_along_axis(running & ~pits, order, axis=1) & ~slow[:, None]
            behind_now = np.diff(np.take_along_axis(clock, order, axis=1), axis=1) < 0
            passes.append((behind_now & clear[:, 1:] & clear[:, :-1]).sum() / runs)

        if slow.any():  # the field closes up behind the safety car
            order = np.argsort(np.where(running, clock, np.inf), axis=1)
            sorted_clock = np.take_along_axis(clock, order, axis=1)
            gaps = np.minimum(np.diff(sorted_clock, axis=1), FOLLOW)
            packed = sorted_clock[:, :1] + np.hstack([np.zeros((runs, 1)), np.cumsum(gaps, axis=1)])
            together = clock.copy()
            np.put_along_axis(together, order, packed, axis=1)
            clock = np.where(slow[:, None], together, clock)

        age = np.where(pits, 0, age)
        stint = stint + pits
        safety = np.maximum(safety - 1, 0)

    # Retired cars finish behind everyone still running, in the order they stopped.
    finished = lasts >= model.laps
    score = np.where(finished, clock, 1e9 - 1e3 * np.minimum(lasts, model.laps))
    return score.argsort(axis=1).argsort(axis=1) + 1
