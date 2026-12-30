"""Learn to rank alerts from simulated shifts, check it on new ones, and save the weights for the page."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score

HERE = Path(__file__).parent
DATA = HERE.parents[1] / "data" / "operations-centre" / "alerts.csv"
PAGE = HERE.parents[1] / "docs" / "operations-centre" / "model.json"
UNSEEN = "update"  # the model on the page never learns from this break-in


# Facts that should never make an alert look more harmless, and facts that should never make it look worse.
LOWERS = {"how often the rule is wrong", "seen before here", "ticket", "IT person"}
PENALTY = 3.0


def fit(rows: pd.DataFrame, features: list[str], signs: bool = True) -> dict:
    """A logistic regression with the direction of each fact fixed, in units the page can use and explain."""
    x = rows[features].to_numpy(float)
    centre, spread = x.mean(axis=0), np.where(x.std(axis=0) > 0, x.std(axis=0), 1.0)
    z, y = (x - centre) / spread, rows["real"].to_numpy(float)

    def loss(w: np.ndarray) -> tuple[float, np.ndarray]:
        chance = z @ w[1:] + w[0]
        error = expit(chance) - y
        value = np.logaddexp(0, chance).sum() - y @ chance + PENALTY / 2 * w[1:] @ w[1:]
        return value, np.r_[error.sum(), z.T @ error + PENALTY * w[1:]]

    bounds = [(None, None)] + [((None, 0) if f in LOWERS else (0, None)) if signs else (None, None) for f in features]
    found = minimize(loss, np.zeros(len(features) + 1), jac=True, method="L-BFGS-B", bounds=bounds).x
    weights = found[1:] / spread
    return {"intercept": round(float(found[0] - weights @ centre), 4), "features": features,
            "weights": [round(float(w), 4) for w in weights], "average": [round(float(a), 4) for a in centre]}


def scores(model: dict, rows: pd.DataFrame) -> np.ndarray:
    return model["intercept"] + rows[model["features"]].to_numpy() @ np.array(model["weights"])


def main() -> None:
    table = pd.read_csv(DATA)
    features = list(table.columns[5:])
    train, check = table[table["set"] == "train"], table[table["set"] == "check"]
    stories = sorted(set(table["story"]) - {"none"})
    without = {story: fit(train[train["story"] != story], features) for story in stories}
    free = {story: fit(train[train["story"] != story], features, signs=False) for story in stories}
    model = without[UNSEEN]
    PAGE.write_text(json.dumps(model) + "\n", encoding="utf-8")
    (HERE / "results" / "unseen.json").write_text(json.dumps(without) + "\n", encoding="utf-8")

    trees = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.06, random_state=0)
    known = train[train["story"] != UNSEEN]
    trees.fit(known[features], known["real"])
    lines = []
    for story in stories:
        rows = check[check["story"] == story]
        for name, value in {"Severity only": rows["severity"], "Ranking model": scores(model, rows),
                            "Ranking model, break-in never seen": scores(without[story], rows),
                            "The same without fixed directions, break-in never seen": scores(free[story], rows),
                            "Boosted trees": trees.predict_proba(rows[features])[:, 1]}.items():
            lines.append({"Break-in": story, "Method": name, "Average precision": round(average_precision_score(rows["real"], value), 3)})
    result = pd.DataFrame(lines).pivot(index="Method", columns="Break-in", values="Average precision")
    result["mean"] = result.mean(axis=1).round(3)
    result.to_csv(HERE / "results" / "ranking.csv")
    chance = 1 / (1 + np.exp(-scores(model, check)))
    bands = pd.cut(chance, [0, 0.1, 0.3, 0.5, 0.7, 0.9, 1])
    trust = check.assign(chance=chance).groupby(bands, observed=True).agg(alerts=("real", "size"), said=("chance", "mean"), real=("real", "mean"))
    trust.round(3).to_csv(HERE / "results" / "calibration.csv")
    print(result.to_string(), "\n", trust.round(3).to_string())
    print(pd.Series(dict(zip(features, model["weights"]))).sort_values().to_string())


if __name__ == "__main__":
    main()
