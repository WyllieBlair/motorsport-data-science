"""Teaches a driver to lap Interlagos from nothing, by trial and error (proximal policy optimisation, a common form of reinforcement learning).

2,048 cars practise at once. They start at random places and speeds, and each steers and works its pedals 20 times a second. A small network decides,
and what earns more distance than expected is made more likely. It is never shown a racing line, a lap by anyone else or which corner is which.
Every ten rounds the driver so far is saved for stages.py. One driver takes about 15 minutes on four processor cores.
Run: python projects/38-race-engineer/driver/learn.py 1    (the number picks the random start; needs torch)
"""

import sys
import time
from pathlib import Path

import numpy as np
import torch
from cars import LONG, SEEN, Cars
from torch import nn

OUT = Path(__file__).parent / "../data/driver"
CARS, STEPS, ROUNDS, PASSES, BATCH = 2048, 48, 700, 4, 8192
FORESIGHT, SMOOTH, CLIP = 0.99, 0.95, 0.2  # a metre won a second from now counts for 0.99 ** 20 of one won at once
CALM = (1.0, 0.3)  # how much it minds moving the steering and the pedals from one decision to the next. Without this it sawed at the wheel on the straights
SPREAD = (-0.5, 0.0)  # how random the steering and pedals are at first, as logarithms


def network(out: int, width: int, last: float) -> nn.Sequential:
    net = nn.Sequential(nn.Linear(SEEN, width), nn.Tanh(), nn.Linear(width, width), nn.Tanh(), nn.Linear(width, out))
    for layer in net[::2]:
        nn.init.orthogonal_(layer.weight, 2**0.5)
        nn.init.zeros_(layer.bias)
    with torch.no_grad():
        net[-1].weight *= last / 2**0.5
    return net


def chance(act: torch.Tensor, mean: torch.Tensor, spread: torch.Tensor) -> torch.Tensor:
    return (-(((act - mean) / spread.exp()) ** 2) / 2 - spread).sum(1)


def main(seed: int) -> None:
    torch.manual_seed(seed)
    rng, out = np.random.default_rng(seed), OUT / str(seed)
    out.mkdir(parents=True, exist_ok=True)
    driver, judge, spread = network(2, 64, 0.01), network(1, 128, 1.0), nn.Parameter(torch.tensor(SPREAD))
    parts = [*driver.parameters(), *judge.parameters(), spread]
    calm = torch.tensor(CALM)
    learner, rate, moved = torch.optim.Adam(parts, eps=1e-5), 1e-3, 0.01

    def starts() -> np.ndarray:
        return np.column_stack([rng.uniform(0, LONG, CARS), rng.uniform(-3, 3, CARS), rng.normal(0, 0.03, CARS), rng.uniform(0, 30, CARS)])

    cars, first, began = Cars(CARS), starts(), time.time()
    for i in range(CARS):
        cars.place(i, *first[i])
    seen = torch.from_numpy(cars.look().copy())
    for turn in range(ROUNDS + 1):
        left = 1 - turn / ROUNDS
        if turn % 10 == 0:
            torch.save({"driver": driver.state_dict(), "spread": spread.data.clone(), "hours": turn * CARS * STEPS * 0.05 / 3600}, out / f"{turn:04d}.pt")
            print(f"round {turn}, {time.time() - began:.0f} s, randomness {spread.exp().tolist()}", flush=True)
        # Practice
        saw, acts, odds, won, over, worth = torch.zeros(STEPS, CARS, SEEN), torch.zeros(STEPS, CARS, 2), *torch.zeros(3, STEPS, CARS), torch.zeros(STEPS + 1, CARS)
        with torch.no_grad():
            for t in range(STEPS):
                mean = driver(seen)
                act = mean + spread.exp() * torch.randn_like(mean)
                saw[t], acts[t], odds[t], worth[t] = seen, act, chance(act, mean, spread), judge(seen)[:, 0]
                cars.run(act.numpy(), starts(), 1000)
                seen, ended = torch.from_numpy(cars.seen.copy()), torch.from_numpy(cars.ended.copy())
                won[t], over[t] = torch.from_numpy(cars.reward.copy()), (ended > 0).float()
                late = ended == 3  # stopped by the clock, not by a mistake, so what would have come next still counts
                if late.any():
                    won[t][late] += FORESIGHT * judge(torch.from_numpy(cars.last.copy())[late])[:, 0]
            worth[STEPS], better, run = judge(seen)[:, 0], torch.zeros(STEPS, CARS), torch.zeros(CARS)
            for t in reversed(range(STEPS)):
                run = won[t] + FORESIGHT * worth[t + 1] * (1 - over[t]) - worth[t] + FORESIGHT * SMOOTH * (1 - over[t]) * run
                better[t] = run
            goal = better + worth[:STEPS]
            after = torch.cat([saw[1:], seen[None]])
            steady = 1 - over  # an attempt that ended has no next decision to compare with
        # Learning from it. The size of the steps follows how far the driver moved last time.
        saw, acts, odds, better, goal, after, steady = (x.flatten(0, 1) for x in (saw, acts, odds, better, goal, after, steady))
        rate = min(max(rate * (1.3 if moved < 0.006 else 0.7 if moved > 0.015 else 1), 5e-5), 3e-3)
        learner.param_groups[0]["lr"] = rate * min(1, 2 * left + 0.05)
        scale = max(goal.var().item(), 1)
        for _ in range(PASSES):
            for b in torch.randperm(CARS * STEPS).split(BATCH):
                mean = driver(saw[b])
                moves = ((driver(after[b]) - mean) ** 2 * calm).sum(1) * steady[b]
                ratio, gain = (chance(acts[b], mean, spread) - odds[b]).exp(), (better[b] - better[b].mean()) / (better[b].std() + 1e-6)
                loss = -torch.min(ratio * gain, ratio.clamp(1 - CLIP, 1 + CLIP) * gain).mean() + 0.5 * ((judge(saw[b])[:, 0] - goal[b]) ** 2).mean() / scale - 0.003 * left * spread.sum() + moves.mean()
                learner.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(parts, 0.5)
                learner.step()
                spread.data.clamp_(min=-1.2 - 1.3 * min(1, 1.4 * (1 - left)))  # it must keep trying things, less and less
        with torch.no_grad():
            b = torch.randperm(CARS * STEPS)[:BATCH]
            moved = (odds[b] - chance(acts[b], driver(saw[b]), spread)).mean().item()


if __name__ == "__main__":
    torch.set_num_threads(2)
    main(int(sys.argv[1]))
