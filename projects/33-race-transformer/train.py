"""Train the race model.

    python train.py --name trial --until 2022 --check 2023 2024
"""

import argparse
import json
import sqlite3
import time
from pathlib import Path

import numpy as np
import torch

from racelab import unfold, unfold_model as um
from racelab.unfold import ON, PIT, NO_CIRCUIT

HERE = Path(__file__).parent
MODELS = HERE / "data"


def guess_stops(races, until):
    """Mark the pit stops of seasons before 2011, which have lap times but no stop records."""
    from sklearn.ensemble import HistGradientBoostingClassifier

    def table(race):
        clean = np.where(race.event == PIT, np.nan, race.seconds) if race.year >= unfold.FIRST_STOPS else race.seconds
        with np.errstate(all="ignore"):
            against = np.log(race.seconds / np.nanmedian(clean, axis=1, keepdims=True))
        padded = np.pad(against, ((2, 3), (0, 0)), constant_values=np.nan)
        near = [padded[i:i + race.laps] for i in range(6)]
        lap = np.broadcast_to(np.arange(race.laps)[:, None] / race.laps, race.seconds.shape)
        there = np.isfinite(race.seconds)
        return np.stack([*near, near[2] + near[3], lap], -1)[there], there

    known = [r for r in races if unfold.FIRST_STOPS <= r.year <= until]
    fit, held = [r for i, r in enumerate(known) if i % 5], known[::5]
    join = lambda rs: (np.concatenate([table(r)[0] for r in rs]),
                       np.concatenate([(r.event == PIT)[np.isfinite(r.seconds)] for r in rs]))
    learner = HistGradientBoostingClassifier(random_state=0).fit(*join(fit))
    x, truth = join(held)
    said = learner.predict(x)
    score = {"precision": float((said & truth).sum() / said.sum()), "recall": float((said & truth).sum() / truth.sum())}
    for race in races:
        if race.year < unfold.FIRST_STOPS:
            x, there = table(race)
            stop = np.zeros(there.shape, bool)
            stop[there] = learner.predict(x)
            race.event[stop & (race.event == ON)] = PIT
    return score


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--name", required=True)
    ask.add_argument("--since", type=int, default=1996)
    ask.add_argument("--until", type=int, default=2022)
    ask.add_argument("--check", type=int, nargs="*", default=[2023, 2024])
    ask.add_argument("--epochs", type=int, default=20)
    ask.add_argument("--width", type=int, default=96)
    ask.add_argument("--blocks", type=int, default=3)
    ask.add_argument("--dropout", type=float, default=0.1)
    ask.add_argument("--rate", type=float, default=1e-3)
    ask.add_argument("--decay", type=float, default=0.05)
    ask.add_argument("--recent", type=float, default=0.0, help="extra weight on recent seasons")
    ask.add_argument("--leader", type=float, default=4.0)
    ask.add_argument("--passing", type=float, default=2.0)
    ask.add_argument("--batch", type=int, default=4)
    ask.add_argument("--seed", type=int, default=0)
    ask.add_argument("--minutes", type=float, default=1e9)
    a = ask.parse_args()
    MODELS.mkdir(exist_ok=True)
    torch.manual_seed(a.seed)
    dice = np.random.default_rng(a.seed)
    db = sqlite3.connect(Path(unfold.__file__).parents[2] / "data" / "f1.sqlite")
    races = unfold.load(db, a.since, max([a.until, *a.check]))
    stops = guess_stops(races, a.until) if a.since < unfold.FIRST_STOPS else None
    names = sorted({r.circuit for r in races if r.year <= a.until})
    circuits = {name: i + 1 for i, name in enumerate(names)}
    rows = [unfold.sequence(r, a.until) for r in races]
    where = [um.circuit_id(circuits, r.circuit) for r in races]
    learn = [i for i, r in enumerate(races) if r.year <= a.until]
    check = [i for i, r in enumerate(races) if r.year in a.check]
    chance = np.exp(a.recent * np.array([races[i].year - a.until for i in learn]) / 10)
    chance /= chance.sum()
    model = um.RaceModel(um.Shape(a.width, 4, a.blocks, 2, a.dropout, last_year=a.until))
    decayed = [p for p in model.parameters() if p.ndim > 1]
    other = [p for p in model.parameters() if p.ndim < 2]
    tune = torch.optim.AdamW([{"params": decayed, "weight_decay": a.decay}, {"params": other, "weight_decay": 0}], lr=a.rate)
    steps = a.epochs * (len(learn) // a.batch)
    print(f"{len(learn)} races to learn from, {len(check)} to check, {sum(p.numel() for p in model.parameters()):,} weights, "
          f"{steps} steps, old stops {stops}", flush=True)

    def score():
        model.eval()
        with torch.no_grad():
            both = [um.losses(model, um.collate([rows[i]], [where[i]])) for i in check]
        model.train()
        event, passes, lap = (torch.cat([b[k] for b in both]) for k in range(3))
        return [float(event.mean()), float((passes.sum() + lap.sum()) / len(lap))]

    log, start, total, best = [], time.time(), [], np.inf
    for step in range(steps):
        for group in tune.param_groups:
            group["lr"] = a.rate * um.cosine(step, steps)
        some = dice.choice(learn, a.batch, replace=False, p=chance)
        hidden = [NO_CIRCUIT if dice.random() < 0.1 else where[i] for i in some]
        batch = um.collate([rows[i] for i in some], hidden)
        event, passes, lap = um.losses(model, batch)
        # The leader sets the pace for everyone, so a safety car starts and ends with that one lap time.
        leads = (batch["bin"] >= 0).nonzero()[:, 2] == 0
        weight = torch.where(leads, a.leader, 1.0)
        loss = event.mean() + a.passing * passes.mean() + (lap * weight).sum() / weight.sum()
        tune.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        tune.step()
        total.append([float(event.detach().mean()), float((passes.detach().sum() + lap.detach().sum()) / len(lap))])
        if (step + 1) % (len(learn) // a.batch) == 0:
            seen = score() if check else [0, 0]
            log.append({"step": step + 1, "learn": np.mean(total, 0).tolist(), "check": seen, "minutes": (time.time() - start) / 60})
            total = []
            print(json.dumps(log[-1]), flush=True)
            if sum(seen) < best or not check:
                best = sum(seen)
                um.save(MODELS / f"{a.name}.pt", model, circuits, settings=vars(a), log=log, old_stops=stops)
    print("done", best)


if __name__ == "__main__":
    main()
