"""Did the model work out what a safety car is? Nobody told it: it saw only lap times, stops and retirements.

Reads the model's own view of each race before each lap, and tests whether a straight-line rule on it
says that the safety car is out. The rule learns from earlier seasons and is scored on later ones.

    python look_inside.py --name final --fit 2015 2024 --years 2025 2026
"""

import argparse
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

from racelab import cautions, unfold, unfold_model as um
from racelab.unfold import INPUTS

HERE = Path(__file__).parent


def views(model, circuits, race, last_year):
    """The model's view before each lap, averaged over the cars still running, and the two inputs that show the field's speed."""
    row = unfold.sequence(race, last_year)
    x, alive = torch.from_numpy(row["x"])[None], torch.from_numpy(row["alive"])[None]
    with torch.no_grad():
        seen = model.look(x, alive, torch.tensor([um.circuit_id(circuits, race.circuit)]))[0].numpy()
    weight = row["alive"][..., None] / np.maximum(row["alive"].sum(1), 1)[:, None, None]
    speed = [INPUTS.index("field_speed"), INPUTS.index("field_change")]
    return (seen * weight).sum(1), row["x"][:, 0, speed]


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--name", required=True)
    ask.add_argument("--fit", type=int, nargs=2, default=[2015, 2022])
    ask.add_argument("--years", type=int, nargs="+", default=[2023, 2024])
    ask.add_argument("--save")
    a = ask.parse_args()
    db = sqlite3.connect(Path(unfold.__file__).parents[2] / "data" / "f1.sqlite")
    model, kept = um.load(HERE / "data" / f"{a.name}.pt")
    torch.manual_seed(0)
    blank = um.RaceModel(model.shape).eval()  # the same network before any training
    first, last = min(a.fit[0], *a.years), max(a.fit[1], *a.years)
    _, events = cautions.history(db, first, last)
    known = {race: list(zip(own["Lap"], own["End"])) for race, own in events.groupby("Race")}
    parts, labels = {"fit": [], "test": []}, {"fit": [], "test": []}
    for race in unfold.load(db, first, last):
        group = "test" if race.year in a.years else "fit" if a.fit[0] <= race.year <= a.fit[1] else None
        if not group:
            continue
        out = np.zeros(race.laps, bool)
        for lap, end in known.get(race.race_id, []):
            out[int(lap):int(end) - 1] = True  # the row for a lap is the view before it, so the lap that brought it out is over
        mine, speed = views(model, kept["circuits"], race, model.shape.last_year)
        raw, _ = views(blank, kept["circuits"], race, model.shape.last_year)
        parts[group].append((mine, speed, raw, out))
        labels[group] += [(race.year, race.name, lap) for lap in range(race.laps)]
    fit, test = ([np.concatenate([p[k] for p in parts[g]]) for k in range(4)] for g in ("fit", "test"))
    found = {"laps": len(test[3]), "safety car laps": int(test[3].sum())}
    for k, name in enumerate(["what the model has worked out", "field speed alone", "the same network untrained"]):
        scale = StandardScaler().fit(fit[k])
        rule = LogisticRegression(alpha=10, max_iter=3000).fit(scale.transform(fit[k]), fit[3])
        said = rule.predict_proba(scale.transform(test[k]))[:, 1]
        flagged = said > 0.5
        found[name] = {"AUC": round(roc_auc_score(test[3], said), 3), "average precision": round(average_precision_score(test[3], said), 3),
                       "found": round(float(flagged[test[3]].mean()), 3), "right when it says so": round(float(test[3][flagged].mean()), 3)}
    # The single number inside the model that follows the safety car most closely, picked on the earlier seasons.
    each = [roc_auc_score(fit[3], fit[0][:, i]) for i in range(fit[0].shape[1])]
    unit = int(np.argmax(np.abs(np.array(each) - 0.5)))
    way = np.sign(each[unit] - 0.5)
    found["one unit"] = {"unit": unit, "AUC": round(roc_auc_score(test[3], way * test[0][:, unit]), 3)}
    print(json.dumps(found, indent=2))
    if a.save:
        trace = pd.DataFrame(labels["test"], columns=["Year", "Race", "Lap"]).assign(Unit=way * test[0][:, unit], SafetyCar=test[3].astype(int))
        trace.round(3).to_csv(HERE / "results" / f"{a.save}.csv", index=False)
        (HERE / "results" / f"{a.save}.json").write_text(json.dumps(found, indent=2) + "\n")


if __name__ == "__main__":
    main()
