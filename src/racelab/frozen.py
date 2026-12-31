"""Keep a trained model, and the code around it, exactly as they were on the day they were frozen.

Trained models are written as plain numbers, so they give the same answers under any later version
of the libraries that trained them. Code is recorded by its SHA-256 fingerprint.
"""

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from racelab.stops import Model

ROOT = Path(__file__).parents[2]


def plain(model: Model) -> dict:
    """The pit stop model as numbers: every tree's splits and every network's weights."""
    parts = []
    for learner in model.learners:
        if hasattr(learner, "_predictors"):
            trees = []
            for (tree,) in learner._predictors:
                nodes = tree.nodes
                trees.append({
                    "input": [int(x) for x in nodes["feature_idx"]], "limit": [float(x) for x in nodes["num_threshold"]],
                    "left": [int(x) for x in nodes["left"]], "right": [int(x) for x in nodes["right"]],
                    "empty": [int(x) for x in nodes["missing_go_to_left"]], "leaf": [int(x) for x in nodes["is_leaf"]],
                    "value": [round(float(x), 9) for x in nodes["value"]]})
            parts.append({"kind": "trees", "start": float(np.ravel(learner._baseline_prediction)[0]), "trees": trees})
        else:
            fill, scale, net = (step for _, step in learner.steps)
            parts.append({"kind": "network", "fill": fill.statistics_.tolist(), "mean": scale.mean_.tolist(),
                          "scale": scale.scale_.tolist(), "weights": [w.tolist() for w in net.coefs_],
                          "bias": [b.tolist() for b in net.intercepts_]})
    return {"inputs": list(model.inputs), "parts": parts}


def _trees(part: dict, x: np.ndarray) -> np.ndarray:
    total = np.full(len(x), part["start"])
    for tree in part["trees"]:
        t = {name: np.array(values) for name, values in tree.items()}
        at = np.zeros(len(x), dtype=int)
        while (going := t["leaf"][at] == 0).any():
            own = x[np.arange(len(x)), t["input"][at]]
            left = np.where(np.isnan(own), t["empty"][at] == 1, own <= t["limit"][at])
            at = np.where(going, np.where(left, t["left"][at], t["right"][at]), at)
        total += t["value"][at]
    return total


def _network(part: dict, x: np.ndarray) -> np.ndarray:
    x = (np.where(np.isnan(x), part["fill"], x) - part["mean"]) / part["scale"]
    layers = list(zip(part["weights"], part["bias"]))
    for i, (weights, bias) in enumerate(layers):
        x = x @ np.array(weights) + np.array(bias)
        if i < len(layers) - 1:
            x = np.maximum(x, 0)
    return x[:, 0]


def chance(saved: dict, table: pd.DataFrame) -> np.ndarray:
    """The same chances as `Model.predict_proba` gave when it was frozen."""
    x = table[saved["inputs"]].astype(float).to_numpy()
    scores = [(_trees if part["kind"] == "trees" else _network)(part, x) for part in saved["parts"]]
    return np.mean([1 / (1 + np.exp(-s)) for s in scores], axis=0)


def fingerprint(path: Path) -> str:
    # The same on Windows, where git can change the line endings.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def fingerprints(names: list[str], root: Path = ROOT) -> dict[str, str]:
    return {name: fingerprint(root / name) for name in names}


def changed(saved: dict[str, str], root: Path = ROOT) -> list[str]:
    """The files that are no longer as they were when their fingerprints were taken."""
    return [name for name, seen in saved.items()
            if not (root / name).exists() or fingerprint(root / name) != seen]
