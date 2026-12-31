"""A transformer that writes races one car and one lap at a time, and the simulator that runs it.

Each lap is read twice. Every car looks back over its own race and across at the other cars.
Then the lap is written in running order, so each car knows what the cars ahead of it have just
done. Needs PyTorch, which the rest of racelab does not.
"""

import math
from dataclasses import asdict, dataclass

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

from racelab.unfold import BINS, CARS, EDGES, INPUTS, LATE_INPUTS, MARKS, NO_CIRCUIT, OUT, PIT, Field, Race, inside

MOST_LAPS = 90
LOW, HIGH = (torch.tensor(x, dtype=torch.float32) for x in (EDGES[:-1], EDGES[1:]))
MIDDLES = torch.tensor((EDGES[1:] + EDGES[:-1]) / 2, dtype=torch.float32)
WIDTHS = (0.0015, 0.005, 0.02)


@dataclass
class Shape:
    width: int = 96
    heads: int = 4
    blocks: int = 3        # reading: own history, then the other cars
    write_blocks: int = 2  # writing the lap in running order
    dropout: float = 0.1
    circuits: int = 80
    last_year: int = 2024  # the last season it learned from; later ones look like this one


class Attention(nn.Module):
    def __init__(self, shape: Shape):
        super().__init__()
        self.heads, self.drop = shape.heads, shape.dropout
        self.norm = nn.LayerNorm(shape.width)
        self.qkv = nn.Linear(shape.width, 3 * shape.width)
        self.out = nn.Linear(shape.width, shape.width)

    def forward(self, x, mask=None, causal=False, cache=None):
        b, n, d = x.shape
        q, k, v = self.qkv(self.norm(x)).view(b, n, 3, self.heads, d // self.heads).permute(2, 0, 3, 1, 4)
        if cache is not None:
            if "k" in cache:
                k, v, causal = torch.cat([cache["k"], k], 2), torch.cat([cache["v"], v], 2), False
            cache["k"], cache["v"] = k, v
        y = F.scaled_dot_product_attention(q, k, v, attn_mask=mask, is_causal=causal,
                                           dropout_p=self.drop if self.training else 0.0)
        return x + self.out(y.transpose(1, 2).reshape(b, n, d))


class Think(nn.Module):
    def __init__(self, shape: Shape):
        super().__init__()
        self.net = nn.Sequential(nn.LayerNorm(shape.width), nn.Linear(shape.width, 4 * shape.width), nn.GELU(),
                                 nn.Linear(4 * shape.width, shape.width), nn.Dropout(shape.dropout))

    def forward(self, x):
        return x + self.net(x)


class RaceModel(nn.Module):
    def __init__(self, shape: Shape):
        super().__init__()
        self.shape, d = shape, shape.width
        self.read = nn.Linear(len(INPUTS), d)
        self.circuit = nn.Embedding(shape.circuits, d)
        self.lap = nn.Embedding(MOST_LAPS, d)
        self.over_time = nn.ModuleList(Attention(shape) for _ in range(shape.blocks))
        self.over_cars = nn.ModuleList(Attention(shape) for _ in range(shape.blocks))
        self.think = nn.ModuleList(Think(shape) for _ in range(shape.blocks))
        self.place = nn.Embedding(CARS, d)
        self.did = nn.Linear(2, d)
        self.did_event = nn.Embedding(5, d)  # on, pit, out, not recorded, nobody ahead
        self.late = nn.Linear(len(LATE_INPUTS), d)
        self.write = nn.ModuleList(Attention(shape) for _ in range(shape.write_blocks))
        self.write_think = nn.ModuleList(Think(shape) for _ in range(shape.write_blocks))
        self.end = nn.LayerNorm(d)
        self.event_head = nn.Linear(d, 3)
        self.event_in = nn.Embedding(4, d)
        self.time_head = nn.Sequential(nn.Linear(d, 2 * d), nn.GELU(), nn.Linear(2 * d, BINS))
        self.pass_head = nn.Sequential(nn.Linear(d + 1, d), nn.GELU(), nn.Linear(d, 1))
        self.near = nn.Linear(d, MARKS * (len(WIDTHS) + 1))
        self.apply(self._start)

    @staticmethod
    def _start(m):
        if isinstance(m, (nn.Linear, nn.Embedding)):
            nn.init.normal_(m.weight, std=0.02)
            if getattr(m, "bias", None) is not None:
                nn.init.zeros_(m.bias)

    def look(self, x, alive, circuit, lap0=0, caches=None):
        """x: races x laps x cars x inputs. Gives each car's view before each lap."""
        b, t, c, _ = x.shape
        laps = torch.arange(lap0, lap0 + t).clamp(max=MOST_LAPS - 1)
        h = self.read(x) + self.circuit(circuit)[:, None, None] + self.lap(laps)[None, :, None]
        seen = alive.reshape(b * t, 1, 1, c) | torch.eye(c, dtype=torch.bool)[None, None]
        for i, (time, cars, think) in enumerate(zip(self.over_time, self.over_cars, self.think)):
            h = time(h.transpose(1, 2).reshape(b * c, t, -1), causal=True,
                     cache=None if caches is None else caches[i]).view(b, c, t, -1).transpose(1, 2)
            h = think(cars(h.reshape(b * t, c, -1), mask=seen).view(b, t, c, -1))
        return h

    def passing(self, h, event, marks):
        """Score for finishing the lap in front of the car that was ahead."""
        level = marks[..., :1].nan_to_num(0.0).clamp(-0.05, 0.05) * 50
        return self.pass_head(torch.cat([h + self.event_in(event), level], -1))[..., 0]

    def times(self, h, event, marks, passed):
        """Scores for each lap time, once it is known whether the car passes (-1 if nobody was ahead).

        Bumps and steps placed at the car's own marks let it sit behind a rival or repeat a lap.
        """
        h = h + self.event_in(event)
        far = MIDDLES - marks.nan_to_num(9.0)[..., None]
        shapes = torch.stack([torch.sigmoid(far / 0.001), *(torch.exp(-(far / w) ** 2) for w in WIDTHS)], dim=-2)
        scores = self.time_head(h) + torch.einsum("...ms,...msb->...b", self.near(h).unflatten(-1, (MARKS, -1)), shapes)
        level = marks[..., :1].double().clamp(EDGES[0] + 1e-4, EDGES[-1] - 1e-4).float()
        barred = ((passed == 1)[..., None] & (LOW >= level)) | ((passed == 0)[..., None] & (HIGH <= level))
        return scores.masked_fill(barred, -1e9)

    def write_in(self, view, before, before_event, late, place):
        return view + self.did(before) + self.did_event(before_event) + self.late(late) + self.place(place)

    def forward(self, batch):
        x, order, alive = batch["x"], batch["order"], batch["alive"]
        b, t, c, _ = x.shape
        h = self.look(x, alive, batch["circuit"])
        h = h.gather(2, order[..., None].expand_as(h))
        before = F.pad(batch["did"], (0, 0, 1, 0))[:, :, :-1]
        event = batch["event"]
        before_event = F.pad(torch.where(event < 0, 3, event), (1, 0), value=4)[:, :, :-1]
        h = self.write_in(h, before, before_event, batch["late"], torch.arange(c)).view(b * t, c, -1)
        for attend, think in zip(self.write, self.write_think):
            h = think(attend(h, causal=True))
        h = self.end(h).view(b, t, c, -1)
        event = torch.where(event < 0, 3, event)
        return self.event_head(h), self.passing(h, event, batch["marks"]), self.times(h, event, batch["marks"], batch["passed"])


def losses(model, batch):
    """Surprise, in nats, at each event, each pass or failure to pass, and each lap time."""
    events, passing, times = model(batch)
    known, chased, timed = batch["event"] >= 0, batch["passed"] >= 0, batch["bin"] >= 0
    event = F.cross_entropy(events[known], batch["event"][known], reduction="none")
    passes = F.binary_cross_entropy_with_logits(passing[chased], batch["passed"][chased].float(), reduction="none")
    time = F.cross_entropy(times[timed], batch["bin"][timed], reduction="none")
    return event, passes, time


def collate(rows: list[dict], circuits: list[int]) -> dict[str, torch.Tensor]:
    longest = max(len(r["x"]) for r in rows)
    fill = {"event": -1, "bin": -1, "passed": -1}
    out = {}
    for key in rows[0]:
        parts = [np.concatenate([r[key], np.full((longest - len(r[key]), *r[key].shape[1:]), fill.get(key, 0),
                                                  r[key].dtype)]) for r in rows]
        out[key] = torch.from_numpy(np.stack(parts))
    out["circuit"] = torch.tensor(circuits)
    return out


def trim(logits: torch.Tensor, keep: float) -> torch.Tensor:
    """Rule out the least likely outcomes, keeping the likeliest that together hold `keep` of the chance."""
    if keep >= 1:
        return logits
    chance, order = logits.softmax(-1).sort(-1, descending=True)
    out = (chance.cumsum(-1) - chance) >= keep
    return logits.masked_fill(torch.zeros_like(out).scatter(-1, order, out), -1e9)


def pick(logits: torch.Tensor, dice: torch.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Draw from each row, and give how likely each draw was, as a log."""
    drawn = torch.multinomial(logits.softmax(-1), 1, generator=dice)
    return drawn[:, 0].numpy(), logits.log_softmax(-1).gather(1, drawn)[:, 0].numpy()


@torch.no_grad()
def simulate(model: RaceModel, race: Race, circuit: int, start: int, copies: int = 100, seed: int = 0,
             calls: dict[int, int] | None = None, until: int | None = None,
             keep: float = 1.0, leader_keep: float = 1.0) -> dict[str, np.ndarray]:
    """Play the race from after lap `start` to the flag, `copies` times.

    Only laps up to `start` are read from `race`. `calls` fixes one or more cars' next
    stop, as {column: lap}: no stop before that lap, then the model decides again. `until`
    ends the simulation after that lap, with places as they are then. Gives each lap's times and events, the race
    time, and the finishing order.
    """
    model.eval()
    dice, uniform = torch.Generator().manual_seed(seed), np.random.default_rng(seed)
    shape, laps = model.shape, race.laps
    field = Field(race, 1, shape.last_year)
    past = []
    for t in range(start):
        past.append((field.inputs()[0], field.running[0].copy()))
        seconds, event = np.full(CARS, np.nan), np.full(CARS, -1)
        seconds[:field.n], event[:field.n] = race.seconds[t], race.event[t]
        field.advance(seconds[None], event[None])
    where = torch.tensor([circuit])
    caches = [{} for _ in range(shape.blocks)]
    if past:
        x, alive = (torch.from_numpy(np.stack(part))[None] for part in zip(*past))
        model.look(x, alive, where, 0, caches)
        for cache in caches:
            for k in cache:
                own = cache[k]
                cache[k] = own[None].expand(copies, *own.shape).reshape(copies * CARS, *own.shape[1:])
    field = spread(field, copies)
    where, rows = where.expand(copies), np.arange(copies)
    all_seconds = np.full((copies, laps, CARS), np.nan)
    all_events = np.full((copies, laps, CARS), -1)
    all_seconds[:, :start, :field.n], all_events[:, :start, :field.n] = race.seconds[:start], race.event[:start]
    likely = np.zeros((copies, laps, CARS))
    over = np.full(copies, np.inf)  # when the winner takes the flag
    ends = min(laps, until or laps)
    for t in range(start, ends):
        order = field.order()
        x, alive = torch.from_numpy(field.inputs())[:, None], torch.from_numpy(field.running)[:, None]
        view = model.look(x, alive, where, t, caches)[:, 0]
        view = view.gather(1, torch.from_numpy(order)[..., None].expand_as(view))
        write = [{} for _ in range(shape.write_blocks)]
        before, before_event = torch.zeros(copies, 2), torch.full((copies,), 4)
        front, done = np.full(copies, np.nan), np.full((copies, CARS), np.nan)
        seconds, event = np.full((copies, CARS), np.nan), np.full((copies, CARS), -1)
        for i in range(int(field.running.sum(1).max())):
            c = order[:, i]
            here = field.running[rows, c] & (field.total[rows, c] < over)
            usual = field.usual_now(done[:, :i])
            h = model.write_in(view[:, i], before, before_event, torch.from_numpy(field.late(c, front, usual)),
                               torch.tensor(i))[:, None]
            for attend, think, cache in zip(model.write, model.write_think, write):
                h = think(attend(h, cache=cache))
            h = model.end(h[:, 0])
            chance = model.event_head(h)
            for column, stop in (calls or {}).items():
                if t + 1 <= stop:
                    chance[torch.from_numpy(c == column), PIT] = 1e9 if t + 1 == stop else -1e9
            did, sure = pick(chance, dice)
            marks, event_now = field.marks(c, front, usual), torch.from_numpy(did)
            level = inside(marks[:, 0].astype(float))
            score = model.passing(h, event_now, torch.from_numpy(marks))
            passed, sure_pass = pick(torch.stack([torch.zeros_like(score), score], -1), dice)
            passed, sure_pass = np.where(np.isfinite(level), passed, -1), np.where(np.isfinite(level), sure_pass, 0)
            k, sure_lap = pick(trim(model.times(h, event_now, torch.from_numpy(marks), torch.from_numpy(passed)),
                                    keep if i else leader_keep), dice)
            ratio = uniform.uniform(np.where(passed == 0, np.fmax(EDGES[k], level), EDGES[k]),
                                    np.where(passed == 1, np.fmin(EDGES[k + 1], level), EDGES[k + 1]))
            lap = np.where(here & (did != OUT), usual * np.exp(ratio), np.nan)
            went = np.isfinite(lap)
            likely[rows, t, c] = np.where(here, sure, 0) + np.where(went, sure_lap + sure_pass, 0)
            seconds[rows, c], event[rows, c] = lap, np.where(here, did, -1)
            done[:, i] = np.where(did == PIT, np.nan, lap)
            so_far = field.total[rows, c] if t else 0
            front = np.where(went, so_far + np.where(went, lap, 0), front)
            safe = np.where(went, lap, 1)
            before = torch.from_numpy(np.where(went[:, None], np.stack([
                np.clip(np.log(safe / usual), -0.5, 1) * 10, np.clip(np.log(safe / field.usual), -0.5, 1) * 5], -1), 0)
            ).float()
            before_event = torch.from_numpy(np.where(here, did, 3))
            if t == laps - 1:
                over = np.fmin(over, np.where(went, front, np.inf))
        all_seconds[:, t], all_events[:, t] = seconds, event
        field.advance(seconds, event)
    n = field.n
    return {**finish(all_seconds[:, :ends, :n], all_events[:, :ends, :n]), "likely": likely[:, :ends, :n]}


def spread(field: Field, copies: int) -> Field:
    out = object.__new__(Field)
    for name, value in vars(field).items():
        copied = isinstance(value, np.ndarray)
        setattr(out, name, np.repeat(value, copies, axis=0) if copied else value)
    out.copies = copies
    return out


def finish(seconds: np.ndarray, event: np.ndarray) -> dict[str, np.ndarray]:
    """Finishing places from lap times. A lapped car stops at the first line crossing after the winner."""
    total = np.nancumsum(seconds, axis=1)
    laps = np.isfinite(seconds).sum(axis=1)
    copies, length, cars = seconds.shape
    whole = np.where(laps == length, total[:, -1], np.inf)
    flag = whole.min(axis=1)
    crossed = np.where(np.isfinite(seconds), total, np.inf)
    # Laps started before the flag count; the rest never happened.
    begun = np.concatenate([np.zeros((copies, 1, cars)), crossed[:, :-1]], axis=1) < flag[:, None, None]
    seconds = np.where(begun, seconds, np.nan)
    out = ((event == OUT) & begun).any(axis=1)
    laps = np.isfinite(seconds).sum(axis=1)
    time = np.nansum(seconds, axis=1)
    rank = np.stack([np.lexsort((time[i], -laps[i], out[i])) for i in range(copies)])
    place = np.empty_like(rank)
    np.put_along_axis(place, rank, np.arange(cars)[None].repeat(copies, 0), axis=1)
    return {"seconds": seconds, "event": np.where(begun, event, -1), "place": place + 1, "out": out}


def save(path, model: RaceModel, circuits: dict[str, int], **about) -> None:
    torch.save({"shape": asdict(model.shape), "weights": model.state_dict(), "circuits": circuits, **about}, path)


def load(path) -> tuple[RaceModel, dict]:
    kept = torch.load(path, weights_only=True)
    model = RaceModel(Shape(**{"last_year": kept["settings"]["until"], **kept["shape"]}))
    model.load_state_dict(kept["weights"])
    return model.eval(), kept


def circuit_id(circuits: dict[str, int], name: str) -> int:
    return circuits.get(name, NO_CIRCUIT)


def cosine(step: int, steps: int, warm: int = 200) -> float:
    return min(1, (step + 1) / warm) * (0.02 + 0.98 * 0.5 * (1 + math.cos(math.pi * min(1, step / steps))))
