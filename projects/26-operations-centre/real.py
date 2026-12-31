"""Test the page's ranking model, unchanged, on alerts from real detection tools. See aitads.py for the data.

    python real.py    # downloads 96 MB the first time, then takes about a minute
"""

import json
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

import aitads
from train import fit, scores

HERE = Path(__file__).parent
MODEL = HERE.parents[1] / "docs" / "operations-centre" / "model.json"
DAY, NEAR, OPEN, STALE = 86400, 4 * 3600, 8 * 60, 8 * 3600  # as on the page: alerts within 4 hours are related, and one takes 8 minutes
PROBES = {"Web server 400 error code.", "Multiple web server 400 error codes from same source ip."}  # like the page's webProbe
ORDERS = {"arrival": "Oldest first", "severity": "Most serious first", "rare": "Rarest rule first", "model": "Page's model, unchanged",
          "relearned": "Same model, relearned on the other companies"}


def seriousness(level: int) -> int:
    """Wazuh's 0 to 15 as the page's 1 to 3."""
    return 1 if level < 6 else 2 if level < 10 else 3


class Day:
    """One day of alerts at one company, with everything from earlier days as its history."""

    def __init__(self, groups: list[dict], start: float, features: list[str]):
        self.features, self.start = features, start
        self.alerts = [g for g in groups if start <= g["t"] < start + DAY]
        earlier = [g for g in groups if g["t"] < start]
        shifts = (start - groups[0]["t"]) / (8 * 3600)
        self.rate = {rule: n / shifts for rule, n in Counter(g["rule"] for g in earlier).items()}
        self.known = {g["address"] for g in earlier}
        self.past, before = [], Counter((g["rule"], g["thing"]) for g in earlier)
        self.near = {kind: defaultdict(lambda: defaultdict(list)) for kind in ("machine", "person", "address")}
        self.level: dict[str, int] = defaultdict(int)
        for g in self.alerts:
            self.past.append(before[g["rule"], g["thing"]])
            before[g["rule"], g["thing"]] += 1
            self.level[g["rule"]] = max(self.level[g["rule"]], seriousness(g["level"]))
            for kind, table in self.near.items():
                if g[kind] and not (kind == "machine" and g["rule"] in PROBES):
                    table[g[kind]][g["rule"]].append(g["t"])

    def facts(self, i: int, now: float) -> list[float]:
        """The page's 15 facts about one alert. Those these tools don't record, such as IT tickets and travel, are 0."""
        g, count, worst = self.alerts[i], {}, 0
        for kind, table in self.near.items():
            count[kind] = 0
            for rule, times in table.get(g[kind], {}).items() if g[kind] else ():
                if rule != g["rule"] and bisect_right(times, min(now, g["t"] + NEAR)) > bisect_left(times, g["t"] - NEAR):
                    count[kind] += 1
                    worst = max(worst, self.level[rule])
        known = {"severity": seriousness(g["level"]), "how often the rule is wrong": self.rate.get(g["rule"], 0),
                 "seen before here": np.log1p(self.past[i]), "new address": int(bool(g["address"]) and g["address"] not in self.known),
                 "server": 1, "other rules, same machine": min(count["machine"], 4), "other rules, same person": min(count["person"], 4),
                 "other rules, same address": min(count["address"], 3), "worst nearby": worst}
        return [known.get(name, 0) for name in self.features]

    def table(self, now: float) -> pd.DataFrame:
        """Every alert so far, with its facts, and whether anything in it so far was the attacker."""
        seen = [i for i, g in enumerate(self.alerts) if g["t"] <= now]
        rows = pd.DataFrame([self.facts(i, now) for i in seen], columns=self.features, index=seen)
        rows["real"] = [int(any(t <= now for t in self.alerts[i]["first"].values())) for i in seen]
        rows["timed"] = [int(self.alerts[i]["timed"]) for i in seen]
        rows["level"] = [self.alerts[i]["level"] for i in seen]
        rows["rule"] = [self.alerts[i]["rule"] for i in seen]
        return rows


def order(rows: pd.DataFrame, name: str, models: dict[str, dict]) -> np.ndarray:
    """Higher is read sooner. Ties go to the oldest."""
    if name == "arrival":
        return -rows.index.to_numpy(float)
    if name == "severity":
        return rows["level"].to_numpy(float)
    return -rows["how often the rule is wrong"].to_numpy() if name == "rare" else scores(models[name], rows)


def replay(day: Day, when: dict, models: dict[str, dict]) -> dict[str, dict]:
    """An analyst reads one alert every 8 minutes, all day, and drops any that have waited 8 hours."""
    began, taken_over = when["network_scans"][0], when["reverse_shell"][0]
    done, found = {name: set() for name in ORDERS}, {name: {"minutes": None, "read": 0, "real read": 0, "before control": False} for name in ORDERS}
    for now in np.arange(day.start + OPEN, day.start + DAY, OPEN):
        rows = day.table(now)
        rows = rows[[day.alerts[i]["t"] > now - STALE for i in rows.index]]
        for name in ORDERS:
            waiting = rows[~rows.index.isin(done[name])]
            if waiting.empty:
                continue
            value = order(waiting, name, models)
            i = waiting.index[int(np.argmax(value))]
            done[name].add(i)
            result = found[name]
            result["read"] += 1
            result["real read"] += int(waiting["real"][i])
            first = day.alerts[i]["first"].get("break-in")
            if first and first <= now and result["minutes"] is None:
                result["minutes"] = round((now + OPEN - began) / 60, 1)
                result["before control"] = bool(now + OPEN <= taken_over)
    return found


def prepare(company: str) -> tuple:
    features = json.loads(MODEL.read_text())["features"]
    groups, when, counts = aitads.load(company)
    midnight = groups[0]["t"] // DAY * DAY
    days = {"break-in": Day(groups, when["network_scans"][0] // DAY * DAY, features), "theft": Day(groups, midnight + DAY, features)}
    ends = {name: day.table(day.start + DAY) for name, day in days.items()}
    moments = pd.concat([days["break-in"].table(days["break-in"].start + hours * 3600) for hours in (4, 8, 12, 16, 20, 24)])
    return company, groups, when, counts | {"groups": len(groups)}, ends, moments


def check(rows: pd.DataFrame, page: dict) -> dict[str, float]:
    """What the result rests on: one thing changed at a time."""
    anomaly = rows["rule"].str.startswith("AMiner")
    without = {name: page | {"weights": [0 if f == name else w for f, w in zip(page["features"], page["weights"])]}
               for name in ("how often the rule is wrong", "other rules, same address")}
    values = {"Most serious first, AMiner's alerts at the top": rows["level"].where(~anomaly, 15), "Any order at all": np.zeros(len(rows))}
    values |= {f"Page's model without '{name}'": scores(model, rows) for name, model in without.items()}
    return {name: average_precision_score(rows["real"], value) for name, value in values.items()}


def examine(job: tuple) -> tuple[str, dict]:
    company, groups, when, models = job
    return company, replay(Day(groups, when["network_scans"][0] // DAY * DAY, models["model"]["features"]), when, models)


def main() -> None:
    aitads.fetch()
    page = json.loads(MODEL.read_text())
    with Pool(4) as pool:
        ready = pool.map(prepare, aitads.COMPANIES, chunksize=1)
        models = {}
        for company, *_ in ready:
            others = pd.concat([moments for name, *_, moments in ready if name != company], ignore_index=True)
            models[company] = {"model": page, "relearned": fit(others, page["features"])}
        replays = dict(pool.map(examine, [(company, groups, when, models[company]) for company, groups, when, *_ in ready], chunksize=1))

    checks = pd.DataFrame({company: check(ends["break-in"], page) for company, *_, ends, _ in ready})
    checks.assign(mean=checks.mean(axis=1)).round(3).to_csv(HERE / "results" / "real-checks.csv", index_label="check")
    lines, counts = [], []
    for company, _, _, count, ends, _ in ready:
        counts.append({"company": company} | count | {f"{name} day, {kind}": int(value) for name, rows in ends.items()
                                                    for kind, value in (("alerts", len(rows)), ("real", rows["real"].sum()))})
        for name in ORDERS:
            score = {day: average_precision_score(rows["real"], order(rows, name, models[company])) if rows["real"].any() else None
                     for day, rows in ends.items()}
            timed = average_precision_score(ends["break-in"]["timed"], order(ends["break-in"], name, models[company]))
            lines.append({"company": company, "order": name, "break-in": score["break-in"], "theft": score["theft"], "published times": timed} | replays[company][name])
    result = pd.DataFrame(lines).round(3)
    result.to_csv(HERE / "results" / "real-alerts.csv", index=False)
    pd.DataFrame(counts).to_csv(HERE / "results" / "real-counts.csv", index=False)
    print(result.pivot(index="company", columns="order", values="break-in"), result.pivot(index="company", columns="order", values="minutes"), sep="\n")
    print(result.groupby("order")[["break-in", "theft", "published times", "minutes", "real read", "before control"]].agg({"break-in": "mean", "theft": "mean",
          "published times": "mean", "minutes": ["median", "count"], "real read": "sum", "before control": "sum"}).round(3).to_string())


if __name__ == "__main__":
    main()
