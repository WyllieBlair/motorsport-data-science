"""Checks that a frozen model gives the same answers, and that changed files are noticed."""

import json

import numpy as np
import pandas as pd

from racelab import frozen
from racelab.stops import Model, network, trees


def test_a_frozen_model_gives_the_same_chances():
    rng = np.random.default_rng(0)
    table = pd.DataFrame(rng.normal(size=(1500, 4)), columns=list("abcd"))
    stop = pd.Series(rng.random(1500) < 1 / (1 + np.exp(2 - 2 * table["a"] + table["b"] ** 2)))
    table.loc[rng.random(1500) < 0.2, "a"] = np.nan  # gaps to nobody are missing
    model = Model(trees(2, max_iter=30, min_samples_leaf=20) + network(2), list("abcd")).fit(table, stop)
    saved = json.loads(json.dumps(frozen.plain(model)))
    np.testing.assert_allclose(frozen.chance(saved, table), model.predict_proba(table)[:, 1], atol=1e-6)


def test_a_changed_or_missing_file_is_noticed(tmp_path):
    for name in ("a.py", "b.py", "c.py"):
        (tmp_path / name).write_bytes(b"x = 1\ny = 2\n")
    saved = frozen.fingerprints(["a.py", "b.py", "c.py"], tmp_path)
    assert frozen.changed(saved, tmp_path) == []
    (tmp_path / "a.py").write_bytes(b"x = 1\r\ny = 2\r\n")  # only the line endings
    (tmp_path / "b.py").write_bytes(b"x = 2\ny = 2\n")
    (tmp_path / "c.py").unlink()
    assert frozen.changed(saved, tmp_path) == ["b.py", "c.py"]
