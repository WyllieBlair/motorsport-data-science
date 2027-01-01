"""Three LSTMs that watch a bearing's vibration. Needs PyTorch, which the rest of racelab does not.

An LSTM reads recordings in order and carries a memory from one to the next. The first two here learn only from
bearings in the first half of their lives. One squeezes the last 30 recordings into eight numbers and rebuilds them,
the other forecasts the next recording. What they get wrong is the alarm. The third is shown whole lives and learns to
say whether a part is past half of its own.
"""

import numpy as np
import torch
from torch import nn

from racelab.vibration import Bearing, from_new

WINDOW = 30  # recordings read at a time
SIZES = 57, 2  # numbers measured, and speed and load
PICKED = 96  # windows from each bearing in each round


class Rebuild(nn.Module):
    def __init__(self, width: int = 64, code: int = 8):
        super().__init__()
        self.read, self.squeeze = nn.LSTM(sum(SIZES), width, batch_first=True), nn.Linear(width, code)
        self.write, self.out = nn.LSTM(code + SIZES[1], width, batch_first=True), nn.Linear(width, SIZES[0])

    def forward(self, x, turning):
        code = self.squeeze(self.read(torch.cat([x / 3, turning], 2))[0][:, -1])
        spread = code[:, None].expand(-1, x.shape[1], -1)
        return self.out(self.write(torch.cat([spread, turning], 2))[0]) * 3, x


class Forecast(nn.Module):
    def __init__(self, width: int = 64):
        super().__init__()
        self.read = nn.LSTM(sum(SIZES), width, batch_first=True)
        self.out = nn.Sequential(nn.Dropout(0.2), nn.Linear(width + SIZES[1], SIZES[0]))

    def forward(self, x, turning):
        memory = self.read(torch.cat([x[:, :-1] / 3, turning[:, :-1]], 2))[0][:, -1]
        return self.out(torch.cat([memory, turning[:, -1]], 1)) * 3, x[:, -1]


class PastHalf(nn.Module):
    def __init__(self, width: int = 32):
        super().__init__()
        self.read = nn.LSTM(sum(SIZES), width, batch_first=True)
        self.out = nn.Sequential(nn.Dropout(0.4), nn.Linear(width, 1))

    def forward(self, x, turning):
        return self.out(self.read(torch.cat([x / 3, turning], 2))[0][:, -1])[:, 0]


KINDS = {"rebuild": Rebuild, "forecast": Forecast, "failures": PastHalf}


class Seen:
    """One bearing as the networks see it: distances from new, and how far speed and load are from usual."""

    def __init__(self, b: Bearing):
        new = b.turning[: b.new]
        self.x = np.clip(from_new(b), -10, 10).astype("float32")
        self.turning = ((b.turning - new.mean(0)) / np.maximum(new.std(0), 0.02 * b.turning.mean(0))).clip(-5, 5)
        self.turning = self.turning.astype("float32")
        self.healthy = max(len(b) // 2, b.new)  # learning may use hindsight, an alarm may not

    def windows(self, at):
        rows = np.maximum(np.asarray(at)[:, None] + np.arange(1 - WINDOW, 1), 0)
        return torch.from_numpy(self.x[rows]), torch.from_numpy(self.turning[rows])

    def blocks(self):
        return np.array_split(np.arange(len(self.x)), max(1, len(self.x) // 512))


def _batch(learn, picks):
    parts = [s.windows(at) for s, at in zip(learn, picks)]
    return (torch.cat(p) for p in zip(*parts))


class Watcher:
    """A trained network, and how large its mistakes usually are on healthy bearings."""

    def __init__(self, kind: str, learn: list[Seen], seed: int = 0):
        torch.manual_seed(seed)
        self.kind, self.net = kind, KINDS[kind]()
        (self._fit_failures if kind == "failures" else self._fit_healthy)(learn, np.random.default_rng(seed))
        self.net.eval()
        if kind != "failures":
            sizes = [np.mean(self._miss(s)[: s.healthy] ** 2, 0) for s in learn]
            self.usual = np.sqrt(np.median(sizes, 0)) + 0.2

    def _step(self, loss, optimiser):
        optimiser.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(self.net.parameters(), 1)
        optimiser.step()

    def _fit_healthy(self, learn, rng, rounds: int = 40, batches: int = 12):
        optimiser = torch.optim.Adam(self.net.parameters(), 2e-3, weight_decay=1e-5)
        pace = torch.optim.lr_scheduler.OneCycleLR(optimiser, 4e-3, total_steps=rounds * batches)
        for _ in range(rounds):
            x, turning = _batch(learn, [rng.integers(5, s.healthy, PICKED) for s in learn])
            for part in torch.randperm(len(x)).chunk(batches):
                guess, truth = self.net(x[part], turning[part])
                self._step(nn.functional.huber_loss(guess, truth, delta=2.0), optimiser)
                pace.step()

    def _fit_failures(self, learn, rng, rounds: int = 15, batches: int = 36):
        optimiser = torch.optim.AdamW(self.net.parameters(), 2e-3, weight_decay=0.05)
        for _ in range(rounds):
            picks = [rng.integers(0, len(s.x), PICKED) for s in learn]
            x, turning = _batch(learn, picks)
            past = torch.from_numpy(np.concatenate([at >= len(s.x) / 2 for s, at in zip(learn, picks)]).astype("float32"))
            x = x * torch.from_numpy(rng.uniform(0.6, 1.5, (len(x), 1, 1)).astype("float32"))  # so size alone can't decide
            for part in torch.randperm(len(x)).chunk(batches):
                answer = self.net(x[part], turning[part])
                self._step(nn.functional.binary_cross_entropy_with_logits(answer, past[part] * 0.9 + 0.05), optimiser)

    @torch.no_grad()
    def _miss(self, s: Seen) -> np.ndarray:
        found = []
        for at in s.blocks():
            guess, truth = self.net(*s.windows(at))
            found.append(truth - guess if guess.ndim == 2 else truth[:, -1] - guess[:, -1])
        return torch.cat(found).numpy()

    @torch.no_grad()
    def score(self, s: Seen) -> np.ndarray:
        if self.kind == "failures":
            return torch.cat([self.net(*s.windows(at)) for at in s.blocks()]).numpy()
        return np.sqrt(np.mean(np.clip(self._miss(s) / self.usual, -10, 10) ** 2, 1))
