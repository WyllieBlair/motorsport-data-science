"""Spot attacks on a car's internal network after learning only what normal driving looks like.

Three checks, each using only the past, so they could run live:

- Timing: a sender that is new, or that is heard more often than it ever is in normal driving.
- Range: a byte outside every value seen in normal driving.
- Agreement: a slow-moving bit that disagrees with what the rest of the car is saying.

The first two are simple rules. The third is machine learning: a decision tree predicts
each bit from the signals in other senders' messages that usually move with it.
"""

import math
from dataclasses import dataclass, field
from functools import reduce

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.tree import DecisionTreeClassifier

from racelab.canbus import BYTES

GAPS = 10  # messages from one sender used to judge its rate
HURRIES = np.arange(0.9, 0.3, -0.05)  # shares of the shortest normal time to try as the alarm level, strictest first
NEW_SENDER = 3  # messages from unknown senders within a second before the alarm
MARGIN = 0.1  # share of a byte's normal range added to each end
STRANGE, OUT_OF = 3, 6  # strange bytes among a sender's last few messages before the alarm
TICK = 0.1  # seconds between looks at the whole car
WARM_UP = 2.0  # seconds at the start of a recording, before every sender has been heard
WINDOWS = (10, 40)  # looks averaged by the agreement check: 1 and 4 seconds
SLOW = 0.02  # a bit that flips in fewer looks than this can be predicted, unlike a counter
RARE = 0.003  # share of a drive in which a bit must be set, and clear, to count as seen both ways
SEEN = 5  # drives in which a bit must be seen both ways before it is worth predicting
WITNESSES = 5  # other senders asked about each bit
PARTNERS, DEPTH = 6, 4  # signals each tree may use, and how many questions it may ask
ENOUGH = 100_000  # looks used to choose the witnesses
AGREED = 0.2  # disagreement below this arms a pair for the rest of the drive
CEILING = 0.7  # a bit that disagrees more than this in normal driving is not trusted
STRICT = 0.6  # how far the alarm level sits between the worst normal disagreement and total disagreement
QUIET = 60  # seconds: alarms closer together than this count as one


def separate(times: np.ndarray) -> np.ndarray:
    """The start of each alarm, where one that keeps sounding, or returns within a minute, is still the same alarm."""
    times = np.sort(np.asarray(times, dtype=float))
    return times[np.diff(times, prepend=-np.inf) > QUIET]


def starts(alarms: pd.DataFrame) -> pd.DataFrame:
    """One row for each alarm as it starts. A fault that keeps sounding is not new, and must not hide one that is."""
    rows = [pd.DataFrame({"Time": separate(own["Time"]), "Id": sender, "Why": why}) for (sender, why), own in alarms.groupby(["Id", "Why"])]
    return pd.concat(rows).sort_values("Time", ignore_index=True) if rows else alarms.iloc[:0]


@dataclass
class Rules:
    """What normal driving looks like, one sender at a time."""

    span: dict[int, float] = field(default_factory=dict)  # shortest time for GAPS messages
    low: dict[int, np.ndarray] = field(default_factory=dict)
    high: dict[int, np.ndarray] = field(default_factory=dict)
    hurry: float = 0.6  # arriving in less than this share of the shortest normal time is too often

    def learn(self, log: pd.DataFrame) -> "Rules":
        for sender, own in log.groupby("Id"):
            time, data = own["Time"].to_numpy(), own[BYTES].to_numpy()
            span = (time[GAPS:] - time[:-GAPS]).min() if len(time) > GAPS else np.inf
            self.span[sender] = min(self.span.get(sender, np.inf), span)
            self.low[sender] = np.minimum(self.low.get(sender, 255), data.min(axis=0))
            self.high[sender] = np.maximum(self.high.get(sender, 0), data.max(axis=0))
        return self

    def join(self, other: "Rules") -> "Rules":
        """The rules that both sets of recordings would give."""
        both = Rules(dict(self.span), dict(self.low), dict(self.high), self.hurry)
        for sender in other.span:
            both.span[sender] = min(both.span.get(sender, np.inf), other.span[sender])
            both.low[sender] = np.minimum(both.low.get(sender, 255), other.low[sender])
            both.high[sender] = np.maximum(both.high.get(sender, 0), other.high[sender])
        return both

    def timing(self, log: pd.DataFrame) -> pd.DataFrame:
        """Moments when a sender is new or too frequent."""
        alarms = []
        known = log["Id"].isin(list(self.span))
        new = log[~known]
        time = new["Time"].to_numpy()
        crowded = np.flatnonzero(time[NEW_SENDER - 1:] - time[:len(time) - NEW_SENDER + 1] < 1) + NEW_SENDER - 1
        alarms.append(new.iloc[crowded][["Time", "Id"]].assign(Why="new sender"))
        for sender, own in log[known].groupby("Id"):
            time = own["Time"].to_numpy()
            if len(time) > GAPS and np.isfinite(self.span[sender]):
                soon = np.flatnonzero(time[GAPS:] - time[:-GAPS] < self.hurry * self.span[sender]) + GAPS
                alarms.append(pd.DataFrame({"Time": time[soon], "Id": sender, "Why": "too often"}))
        return pd.concat(alarms).sort_values("Time", ignore_index=True)

    def range(self, log: pd.DataFrame) -> pd.DataFrame:
        """Moments when a sender keeps sending a byte outside its normal range.

        Values already there as the recording starts are taken as normal, because
        temperatures and distance counters differ from one drive to the next.
        """
        alarms = []
        for sender, own in log[log["Id"].isin(list(self.low))].groupby("Id"):
            data = own[BYTES].to_numpy()
            opening = data[:max(1, np.searchsorted(own["Time"].to_numpy(), WARM_UP))]
            odd = (data < np.minimum(self.low[sender], opening.min(axis=0))) | (data > np.maximum(self.high[sender], opening.max(axis=0)))
            if odd.any():
                count = np.cumsum(np.vstack([np.zeros((OUT_OF, 8)), odd]), axis=0)
                recent = count[OUT_OF:] - count[:-OUT_OF]
                row, byte = np.nonzero(recent >= STRANGE)
                alarms.append(pd.DataFrame({"Time": own["Time"].to_numpy()[row], "Id": sender, "Why": [f"byte {b}" for b in byte]}))
        if not alarms:
            return pd.DataFrame({"Time": [], "Id": [], "Why": []})
        return pd.concat(alarms).sort_values("Time", ignore_index=True)


def learn_rules(recordings: list[pd.DataFrame], per_hour: float = 1) -> Rules:
    """Learn from normal recordings, leaving each out in turn to see how far a new drive strays from the rest.

    Every byte's range is widened by the furthest any drive strayed and a tenth more, and the timing
    level is the strictest that gives no more than the allowed false alarms.
    """
    each = [Rules().learn(log) for log in recordings]
    others = [reduce(Rules.join, each[:i] + each[i + 1:]) for i in range(len(each))]
    rules = reduce(Rules.join, each)
    allowed = per_hour * sum(log["Time"].iloc[-1] for log in recordings) / 3600
    for rules.hurry in HURRIES:
        for rest in others:
            rest.hurry = rules.hurry
        if sum(len(separate(rest.timing(log)["Time"])) for rest, log in zip(others, recordings)) <= allowed:
            break
    for sender in rules.low:
        stray = np.zeros(8, int)
        for own, rest in zip(each, others):
            if sender in own.low and sender in rest.low:
                stray = np.maximum(stray, rest.low[sender].astype(int) - own.low[sender])
                stray = np.maximum(stray, own.high[sender].astype(int) - rest.high[sender])
        stray = stray + MARGIN * (rules.high[sender].astype(int) - rules.low[sender])
        rules.low[sender] = rules.low[sender].astype(int) - stray
        rules.high[sender] = rules.high[sender].astype(int) + stray
    return rules


def looks(log: pd.DataFrame, senders: np.ndarray) -> np.ndarray:
    """The latest message from every sender, ten times a second, after the warm-up."""
    ticks = np.arange(WARM_UP, log["Time"].iloc[-1], TICK)
    state = np.zeros((len(ticks), len(senders), 8), np.uint8)
    for place, sender in enumerate(senders):
        own = log[log["Id"] == sender]
        if len(own):
            last = np.searchsorted(own["Time"].to_numpy(), ticks, side="right") - 1
            state[:, place] = np.where(last[:, None] >= 0, own[BYTES].to_numpy()[np.maximum(last, 0)], 0)
    return state


def bits(state: np.ndarray) -> np.ndarray:
    return np.unpackbits(state.reshape(len(state), -1), axis=1)


def smooth(gap: np.ndarray, window: int) -> np.ndarray:
    """The mean of the last few looks, or zero until there are enough."""
    total = np.cumsum(np.vstack([np.zeros((1, gap.shape[1])), gap]), axis=0)
    out = np.zeros_like(gap)
    if len(gap) >= window:
        out[window - 1:] = (total[window:] - total[:-window]) / window
    return out


def standard(values: np.ndarray) -> np.ndarray:
    values = values - values.mean(axis=0)
    return values / np.maximum(values.std(axis=0), 1e-6)


class Agreement:
    """Checks each slow bit against several witnesses: other senders whose signals usually move with it.

    Each witness is asked separately. A fake message can fool the parts of the car that
    listen to it, and they then repeat the lie, so one honest witness has to be enough.
    """

    def __init__(self, senders: np.ndarray):
        self.senders = senders
        places = np.arange(len(senders))
        self.owner = np.concatenate([np.repeat(places, 8), np.repeat(places, 64)])

    def signals(self, state: np.ndarray) -> np.ndarray:
        """Every byte, then every bit, as numbers a model can use."""
        return np.hstack([state.reshape(len(state), -1), bits(state)])

    def choose(self, signals: np.ndarray) -> list[tuple[int, np.ndarray]]:
        """Pairs of a wanted bit and the signals of one witness that move with it most."""
        some = standard(signals[::math.ceil(len(signals) / ENOUGH)].astype(np.float32))
        link = np.abs(some[:, len(self.senders) * 8 + self.wanted].T @ some) / len(some)
        pairs = []
        for i, bit in enumerate(self.wanted):
            link[i, self.owner == bit // 64] = 0  # a sender cannot vouch for itself
            best = np.hstack([link[i, :len(self.senders) * 8].reshape(-1, 8),
                              link[i, len(self.senders) * 8:].reshape(-1, 64)]).max(axis=1)
            for witness in np.argsort(-best, kind="stable")[:WITNESSES]:
                own = np.flatnonzero(self.owner == witness)
                pairs.append((bit, np.sort(own[np.argsort(-link[i, own], kind="stable")[:PARTNERS]])))
        return pairs

    def train(self, signals: np.ndarray) -> list[DecisionTreeClassifier]:
        def one(bit, partners):
            tree = DecisionTreeClassifier(max_depth=DEPTH, min_samples_leaf=20, random_state=0)
            return tree.fit(signals[:, partners], signals[:, len(self.senders) * 8 + bit] > 0)
        return Parallel(-1, prefer="threads")(delayed(one)(*pair) for pair in self.pairs)

    def gaps(self, trees: list, signals: np.ndarray) -> np.ndarray:
        """How far each bit is from what its witness implies, averaged over each window: window, look, pair.

        A pair counts only once it has agreed in this drive, as some settings differ from drive to drive.
        """
        gap = np.zeros((len(signals), len(trees)), np.float32)
        for i, (tree, (bit, partners)) in enumerate(zip(trees, self.pairs)):
            gap[:, i] = np.abs(signals[:, len(self.senders) * 8 + bit] - tree.predict_proba(signals[:, partners])[:, -1])
        means = np.stack([smooth(gap, w) for w in WINDOWS])
        agreed = means[0] < AGREED
        agreed[:WINDOWS[0]] = False
        return means * np.maximum.accumulate(agreed, axis=0)

    def fit(self, recordings: list[np.ndarray]) -> "Agreement":
        """Learn from normal drives. Each is left out in turn, to see how far a witness can be wrong on a new drive."""
        each = [bits(r) for r in recordings]
        flips = sum(np.count_nonzero(b[1:] != b[:-1], axis=0) for b in each) / sum(len(b) for b in each)
        seen = sum((np.minimum(b.mean(axis=0), 1 - b.mean(axis=0)) > RARE).astype(int) for b in each)
        self.wanted = np.flatnonzero((flips < SLOW) & (seen >= SEEN))
        drives = [self.signals(r) for r in recordings]
        self.pairs = self.choose(np.concatenate(drives))
        peaks = [self.gaps(self.train(np.concatenate(drives[:i] + drives[i + 1:])), drives[i]).max(axis=1) for i in range(len(drives))]
        normal = np.max(peaks, axis=0)  # window, pair
        trusted = (normal <= CEILING).any(axis=0)
        self.pairs = [pair for pair, keep in zip(self.pairs, trusted) if keep]
        self.normal = normal[:, trusted]
        self.trees = self.train(np.concatenate(drives))
        return self

    def level(self, normal: np.ndarray) -> np.ndarray:
        """The alarm level for each pair: part of the way from its worst normal disagreement to total disagreement."""
        return np.where(normal <= CEILING, normal + STRICT * (1 - normal), np.inf)

    def alarms(self, state: np.ndarray) -> pd.DataFrame:
        """Moments when a bit disagrees with one of its witnesses by more than the alarm level."""
        over = (self.gaps(self.trees, self.signals(state)) > self.level(self.normal)[:, None]).any(axis=0)
        look, pair = np.nonzero(over)
        bit = np.array([p[0] for p in self.pairs])[pair]
        witness = self.senders[np.array([self.owner[p[1][0]] for p in self.pairs])[pair]]
        return pd.DataFrame({"Time": WARM_UP + look * TICK, "Id": self.senders[bit // 64],
                             "Why": [f"byte {b // 8} bit {b % 8} against {w:03X}" for b, w in zip(bit % 64, witness)]})


def for_the_page(rules: Rules, agreement: Agreement) -> dict:
    """Everything the checks learned, as plain numbers for the interactive page."""
    place = {int(sender): i for i, sender in enumerate(agreement.senders)}
    pairs = []
    for (bit, partners), tree, level in zip(agreement.pairs, agreement.trees, agreement.level(agreement.normal).T):
        nodes = tree.tree_
        chance = nodes.value[:, 0, -1] / nodes.value[:, 0].sum(axis=1) if nodes.value.shape[2] > 1 else np.full(nodes.node_count, float(tree.classes_[0]))
        pairs.append({"bit": int(bit), "from": partners.tolist(), "level": [round(float(v), 5) if np.isfinite(v) else None for v in level],
                      "witness": int(agreement.owner[partners[0]]),
                      # each node: signal to ask about, value to compare, where to go if it is no more than that, where if it is
                      "tree": [[int(f), float(t), int(a), int(b)] if a >= 0 else [round(float(c), 5)]
                               for f, t, a, b, c in zip(nodes.feature, nodes.threshold, nodes.children_left, nodes.children_right, chance)]})
    return {"senders": list(place), "hurry": round(float(rules.hurry), 2),
            "span": [round(float(rules.span[s]), 6) if np.isfinite(rules.span[s]) else None for s in place],
            "low": [np.round(rules.low[s], 2).tolist() for s in place], "high": [np.round(rules.high[s], 2).tolist() for s in place], "pairs": pairs}
