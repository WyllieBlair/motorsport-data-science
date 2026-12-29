"""Pit strategy for an endurance race, where cautions arrive at random.

The race is a fixed number of laps. Before each lap the team can stay out, stop
for fuel, or stop for fuel and tyres. Dynamic programming finds the choice with
the lowest expected time loss in every situation the car can be in, so the
answer is a rule to follow rather than a list of laps.

Fuel is counted in units: a green lap burns GREEN_BURN and a caution lap
CAUTION_BURN. Time loss is measured against a car on new tyres that never stops.
"""

from dataclasses import dataclass

import numpy as np

GREEN, CLOSED, OPEN = 0, 1, 2  # track states: under caution the pits are shut for the first lap
STAY, FUEL, TYRES = 0, 1, 2
GREEN_BURN, CAUTION_BURN = 2, 1
BURN = np.array([GREEN_BURN, CAUTION_BURN, CAUTION_BURN])
TYRE_SHARE = 0.6  # the simple rule changes tyres at this share of their fair life
IMPOSSIBLE = 1e7  # cost of running out of fuel or tyres


@dataclass(frozen=True)
class Race:
    laps: int
    stint_laps: int  # green laps on a full tank
    tyre_sets: int  # including the set the car starts on
    max_tyre_age: int  # green laps
    caution_rate: float  # chance that a caution starts, per green lap
    caution_laps: float  # average length
    refuel: float  # seconds to fill an empty tank
    tyre_change: float  # seconds, done while refuelling
    pit_lane: float  # seconds lost driving through the pits under green
    caution_stop: float  # seconds of track position lost by stopping under caution
    closed_penalty: float  # extra seconds for having to stop while the pits are shut
    wear: float  # seconds lost per lap of tyre age

    @property
    def tank(self) -> int:
        return GREEN_BURN * self.stint_laps

    def transitions(self) -> np.ndarray:
        """Chance of moving from each track state (row) to each other (column)."""
        end = 1 / (self.caution_laps - 1)
        return np.array([
            [1 - self.caution_rate, self.caution_rate, 0],
            [0, 0, 1],
            [end, 0, 1 - end],
        ])

    def stop_cost(self, added, track, tyres):
        """Seconds lost by a stop that adds this many units of fuel."""
        work = np.maximum(self.refuel * added / self.tank, self.tyre_change if tyres else 0)
        green = self.pit_lane + work
        return np.select([track == GREEN, track == OPEN], [green, self.caution_stop],
                         green + self.closed_penalty)


def solve(race: Race) -> tuple[float, np.ndarray]:
    """Expected time loss, and the best action for every situation.

    The policy is indexed by laps left, fuel units, tyre age, new sets left and
    track state.
    """
    fuel = np.arange(race.tank + 1)
    shape = (race.tank + 1, race.max_tyre_age + 1, race.tyre_sets, 3)
    policy = np.zeros((race.laps + 1, *shape), dtype=np.uint8)
    value = np.zeros(shape, dtype=np.float32)
    chance = race.transitions()
    age = np.arange(race.max_tyre_age + 1)

    for left in range(1, race.laps + 1):
        expected = value @ chance.T.astype(np.float32)  # by fuel, age and sets after this lap
        run = np.full(shape, IMPOSSIBLE, dtype=np.float32)
        run[GREEN_BURN:, :-1, :, GREEN] = (expected[:-GREEN_BURN, 1:, :, GREEN]
                                          + (race.wear * age[:-1])[:, None])
        for track in (CLOSED, OPEN):
            run[CAUTION_BURN:, :, :, track] = expected[:-CAUTION_BURN, :, :, track]

        full = min(race.tank, GREEN_BURN * left)
        options = np.full((3, *shape), IMPOSSIBLE, dtype=np.float32)
        options[STAY] = run
        for track in (GREEN, CLOSED, OPEN):
            for action in (FUEL, TYRES):
                cost = race.stop_cost(np.maximum(full - fuel, 0), track, action == TYRES)
                cost = cost[:, None, None].astype(np.float32)
                if action == FUEL:
                    options[FUEL, ..., track] = cost + run[full, :, :, track]
                else:
                    options[TYRES, :, :, 1:, track] = cost + run[full, 0, :-1, track]
        policy[left] = options.argmin(axis=0)
        value = options.min(axis=0)
    return float(value[min(race.tank, GREEN_BURN * race.laps), 0, race.tyre_sets - 1, GREEN]), policy


def draw_cautions(race: Race, runs: int, seed: int = 0) -> np.ndarray:
    """Track state on every lap of many races. Every race starts under green."""
    rng = np.random.default_rng(seed)
    steps = race.transitions().cumsum(axis=1)
    track = np.zeros((runs, race.laps), dtype=np.int8)
    for lap in range(1, race.laps):
        draw = rng.random(runs)[:, None]
        track[:, lap] = np.minimum((draw >= steps[track[:, lap - 1]]).sum(axis=1), 2)
    return track


def optimal(policy: np.ndarray):
    def choose(left, fuel, age, sets, track):
        return policy[left, fuel, age, sets, track]
    return choose


def fixed_rule(race: Race, caution_share: float):
    """Stop when the tank is empty, or under caution once this share of it is used.

    A share above 1 ignores cautions. Tyres are changed at a stop once they have
    done their share of the laps left, given the new sets left.
    """
    def choose(left, fuel, age, sets, track):
        empty = fuel < BURN[track]
        early = (track == OPEN) & (1 - fuel / race.tank >= caution_share) & (fuel < GREEN_BURN * left)
        due = age >= TYRE_SHARE * (age + left) / (sets + 1)
        too_old = age + min(left, race.stint_laps) > race.max_tyre_age
        tyres = (sets > 0) & (due | too_old)
        return np.where(empty | early, np.where(tyres, TYRES, FUEL), STAY)
    return choose


def simulate(race: Race, track: np.ndarray, choose) -> dict[str, np.ndarray]:
    """Run one way of deciding through many races."""
    runs = len(track)
    fuel = np.full(runs, min(race.tank, GREEN_BURN * race.laps))
    age = np.zeros(runs, dtype=int)
    sets = np.full(runs, race.tyre_sets - 1)
    loss = np.zeros(runs)
    stops = np.zeros((runs, race.laps), dtype=bool)
    for lap in range(race.laps):
        left, state = race.laps - lap, track[:, lap]
        action = choose(left, fuel, age, sets, state)
        stop, tyres = action != STAY, action == TYRES
        full = min(race.tank, GREEN_BURN * left)
        cost = np.where(tyres, race.stop_cost(np.maximum(full - fuel, 0), state, True),
                        race.stop_cost(np.maximum(full - fuel, 0), state, False))
        loss += np.where(stop, cost, 0)
        fuel = np.where(stop, full, fuel)
        age, sets = np.where(tyres, 0, age), sets - tyres
        stops[:, lap] = stop
        green = state == GREEN
        loss += np.where(green, race.wear * age, 0)
        age = age + green
        fuel = fuel - BURN[state]
        if (fuel < 0).any() or (age > race.max_tyre_age).any() or (sets < 0).any():
            raise ValueError("the plan ran out of fuel or tyres")
    return {"loss": loss, "stops": stops}


def longest_drive(stops: np.ndarray, lap_seconds: np.ndarray, stints: int, drivers: int,
                  window: float = 6 * 3600) -> np.ndarray:
    """Most hours any driver spends in the car within any window, for each race.

    Drivers take turns in a fixed order, each staying in for the same number of stints.
    """
    turn = np.cumsum(stops, axis=1) // stints
    ends = np.cumsum(lap_seconds, axis=1)
    worst = np.zeros(len(stops))
    for run in range(len(stops)):
        clock = np.concatenate([[0], ends[run]])
        for driver in range(drivers):
            driving = np.where(turn[run] % drivers == driver, lap_seconds[run], 0)
            total = np.concatenate([[0], np.cumsum(driving)])
            # The busiest window ends at the end of a lap.
            before = np.interp(np.maximum(clock - window, 0), clock, total)
            worst[run] = max(worst[run], (total - before).max())
    return worst / 3600
