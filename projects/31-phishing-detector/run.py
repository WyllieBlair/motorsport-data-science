"""Train the phishing detector on old emails, then test it on newer and different ones.

Writes the model the page uses to docs/phishing-check/model.js, tables to results/ and the figures to docs/assets/.

Usage: python fetch.py && python run.py
       python run.py --develop   # training emails only, which is how the settings and alarm levels were chosen
"""

import argparse
import json
import re
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import beta
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.model_selection import GroupShuffleSplit

from racelab.phishing import Wording, fit, load_curated, load_plens, without_copies, words

HERE = Path(__file__).parent
DATA, RESULTS, DOCS = HERE / "data", HERE / "results", HERE.parents[1] / "docs"
EACH = 6000  # messages taken from each kind in each collection, so no collection swamps the rest
LATE = 2020  # phishing from this year on is held back while the settings are chosen
ALARM, CAREFUL = 0.01, 0.05  # share of ordinary mail, from a collection the model never saw, that each level may flag
NAVY, PURPLE, WHITE, ACCENT, GRID = "#1b1446", "#4a2c9b", "#ffffff", "#ed2024", "#e2ddf0"
SITE_FIGURE = DOCS / "assets" / "phishing-detector.png"
LEAST = 8  # known words needed before the wording is judged
KEYWORDS = set("verify account password suspended urgent click login confirm security update bank expire limited unusual "
               "immediately payment invoice won prize transfer".split())  # the simple rule to beat: a typical warning list


def training() -> pd.DataFrame:
    data = load_curated(DATA / "curated")
    picks = [g.sample(min(len(g), EACH), random_state=0) if kind != "phishing" else g
             for (kind, _), g in data.groupby(["kind", "source"])]
    data = pd.concat(picks, ignore_index=True)
    data["text"] = data["text"].str[:20000]
    return without_copies(data)


def count(data: pd.DataFrame):
    counter = CountVectorizer(analyzer=lambda text: set(words(text)), min_df=20)
    return counter.fit_transform(data["text"]).tocsr(), counter.get_feature_names_out()


def keyword_score(text: str) -> int:
    return len(KEYWORDS & set(words(text)))


def develop(data: pd.DataFrame, counts, names) -> tuple[pd.DataFrame, dict]:
    """Leave out one collection of ordinary mail at a time, and always the late phishing."""
    kinds, sources = data["kind"].to_numpy(), data["source"].to_numpy()
    phishing = kinds == "phishing"
    late = phishing & (data["source"] == "nazario") & (data["year"] >= LATE)
    late = late.to_numpy()
    homes = sorted(set(sources[~phishing]))
    scores, late_scores = [], []
    for home in homes:
        out = sources == home
        model = fit(counts[~out & ~late], names, kinds[~out & ~late], sources[~out & ~late])
        scores.append(pd.DataFrame({"source": home, "kind": data["kind"][out], "score": [model.score(t) for t in data["text"][out]],
                                    "keywords": [keyword_score(t) for t in data["text"][out]]}))
        late_scores.append([model.score(t) for t in data["text"][late]])
    scores = pd.concat(scores)
    ordinary = scores[scores["kind"] == "ordinary"]

    def level(column: str, share: float) -> float:
        """The lowest score that flags no more than this share of ordinary mail, averaged over the collections."""
        options = np.unique(ordinary[column])
        low, high = 0, len(options) - 1
        while low < high:
            middle = (low + high) // 2
            flagged = (ordinary[column] > options[middle]).groupby(ordinary["source"]).mean().mean()
            low, high = (low, middle) if flagged <= share else (middle + 1, high)
        return float(options[low])

    levels = {"alarm": level("score", ALARM), "careful": level("score", CAREFUL), "keywords": level("keywords", ALARM)}
    late_keywords = np.array([keyword_score(t) for t in data["text"][late]])
    rows = []
    for home, part in scores.groupby("source"):
        for kind, group in part.groupby("kind"):
            rows.append((home, kind, len(group), (group["score"] > levels["alarm"]).mean(), (group["keywords"] > levels["keywords"]).mean()))
    late_scores = np.array(late_scores)
    rows.append((f"nazario {LATE} on", "phishing", late.sum(), (late_scores > levels["alarm"]).mean(), (late_keywords > levels["keywords"]).mean()))
    return pd.DataFrame(rows, columns=["Left out", "Kind", "Emails", "Flagged by the model", "Flagged by the keyword rule"]), levels


def export(model: Wording, levels: dict) -> None:
    weights = {w: round(float(v), 3) for w, v in model.weights.items() if abs(v) >= 0.0005}
    body = json.dumps({"start": round(model.start, 4), "alarm": round(levels["alarm"], 4), "careful": round(levels["careful"], 4),
                       "least": LEAST, "weights": weights}, separators=(",", ":"))
    (DOCS / "phishing-check" / "model.js").write_text("// Made by projects/31-phishing-detector/run.py. Single words and their weights: positive leans phishing.\n"
                                                      f"export const MODEL={body};\n", encoding="utf-8")


def page(**data) -> dict:
    """What the page itself says, so the test is of what visitors get."""
    run = subprocess.run(["node", str(HERE / "check.mjs")], input=json.dumps(data), capture_output=True, text=True, check=True)
    return json.loads(run.stdout)


def interval(hits: int, n: int) -> tuple[float, float]:
    """95% interval for a share (Clopper-Pearson)."""
    return (beta.ppf(0.025, hits, n - hits + 1) if hits else 0.0, beta.ppf(0.975, hits + 1, n - hits) if hits < n else 1.0)


def test_sets() -> dict[str, pd.DataFrame]:
    plens = without_copies(load_plens(DATA / "plens"))
    made_up = pd.read_csv(DATA / "made-up" / "Phishing_validation_emails_v4.csv").rename(columns={"email_text": "text"})
    made_up["kind"] = made_up["email_type"].map({"Phishing Email": "phishing", "Safe Email": "ordinary"})
    ai = pd.read_csv(DATA / "ai" / "Claude.csv").rename(columns={"email_text": "text"}).assign(kind="phishing")
    return {"Real, 2021 to 2026": plens, "Written by a program": made_up, "Written by an AI": ai}


def test(levels: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, every = [], []
    for name, data in test_sets().items():
        anchors = data["anchors"] if "anchors" in data else [[]] * len(data)
        found = page(messages=[{"text": t, "anchors": a} for t, a in zip(data["text"], anchors)])["messages"]
        data = data.assign(verdict=[f["verdict"] for f in found], total=[f["total"] for f in found], signs=[f["signs"] for f in found],
                           keywords=[keyword_score(t) for t in data["text"]], set=name)
        every.append(data)
        for kind, group in data.groupby("kind"):
            for method, flagged in {"Model": group["verdict"] == "alarm", "Model or careful": group["verdict"].isin(["alarm", "careful"]),
                                    "Keyword rule": group["keywords"] > levels["keywords"]}.items():
                low, high = interval(int(flagged.sum()), len(group))
                rows.append((name, kind, method, len(group), int(flagged.sum()), flagged.mean(), low, high))
        if (data["kind"] == "ordinary").any():  # the model held to as many false alarms as the keyword rule makes
            honest, fraud = data[data["kind"] == "ordinary"], data[data["kind"] == "phishing"]
            allowed = int((honest["keywords"] > levels["keywords"]).sum())
            hits = int((fraud["total"] > honest["total"].nlargest(allowed + 1).iloc[-1]).sum())
            rows.append((name, "phishing", "Model, with the keyword rule's false alarms", len(fraud), hits, hits / len(fraud), *interval(hits, len(fraud))))
    return pd.DataFrame(rows, columns=["Emails", "Kind", "Method", "Number", "Flagged", "Share", "Low", "High"]), pd.concat(every)


def host_inputs(hosts: pd.Series) -> np.ndarray:
    """Simple measurements of an address: lengths, hyphens, digits, vowels, how jumbled it is."""
    rows = []
    for host in hosts.str.replace(r"^www\.", "", regex=True):
        parts, letters = host.split("."), pd.Series(list(host)).value_counts(normalize=True).to_numpy()
        name = max(parts[:-1] or parts, key=len)
        rows.append((len(host), len(name), len(parts), host.count("-"), sum(c.isdigit() for c in host), sum(c in "aeiou" for c in name) / len(name),
                     -(letters * np.log2(letters)).sum(), max(map(len, re.findall(r"[^aeiou.\-]+", host)), default=0), len(parts[-1]),
                     *(parts[-1] == end for end in ("com", "org", "net", "edu", "gov"))))
    return np.array(rows, dtype=float)


def test_links() -> tuple[pd.DataFrame, pd.DataFrame, float]:
    """Why there is no model for links, and how often each plain check fires instead."""
    urls = pd.read_csv(DATA / "hosts" / "phiusiil.csv", usecols=["URL", "label"])
    urls["phishing"] = urls["label"] == 0
    rule = (~urls["URL"].str.match(r"https://www\.[^/]+/?$") == urls["phishing"]).mean()
    urls["host"] = urls["URL"].str.extract(r"://([^/:?#]+)")[0].str.lower()
    urls = urls.dropna().drop_duplicates("host").sample(40000, random_state=0)
    owner = urls["host"].str.split(".").str[-2:].str.join(".")
    learn, held = next(GroupShuffleSplit(1, test_size=0.25, random_state=0).split(urls, groups=owner))
    model = HistGradientBoostingClassifier(random_state=0).fit(host_inputs(urls["host"].iloc[learn]), urls["phishing"].iloc[learn])
    sets = {"PhiUSIIL, held back": urls.iloc[held][["host", "phishing"]]}
    for name, file in {"ISCX 2016": "iscx", "PhishStorm 2014": "phishstorm"}.items():
        data = pd.read_csv(DATA / "hosts" / f"{file}_compphish.csv", usecols=["url", "label"]).drop_duplicates("url")
        sets[name] = pd.DataFrame({"host": data["url"].str.lower(), "phishing": data["label"] == 1})
    rows, signs = [], []
    for name, data in sets.items():
        flagged = model.predict(host_inputs(data["host"]))
        rows.append((name, data["phishing"].sum(), flagged[data["phishing"]].mean(), (~data["phishing"]).sum(), flagged[~data["phishing"]].mean()))
        found = page(hosts=data["host"].tolist())["hosts"]
        for sign in ("number", "letters", "brand", "short", "free", "deep"):
            has = np.array([sign in f for f in found])
            signs.append((name, sign, has[data["phishing"]].mean(), has[~data["phishing"]].mean()))
    return (pd.DataFrame(rows, columns=["Addresses", "Phishing", "Caught", "Ordinary", "False alarms"]),
            pd.DataFrame(signs, columns=["Addresses", "Sign", "Phishing", "Ordinary"]), rule)


def plot(development: pd.DataFrame, results: pd.DataFrame, path: Path) -> None:
    """How much phishing and how much honest mail each method flags, on every test."""
    later = development[development["Left out"].str.startswith("nazario")].iloc[0]
    old = development[(development["Kind"] == "ordinary")]
    columns = ["Flagged by the model", "Flagged by the keyword rule"]
    rows = {("phishing", "Real, 2020 to 2022"): later[columns].tolist(), ("ordinary", "Real, 1998 to 2008"): old[columns].mean().tolist()}
    table = results.set_index(["Kind", "Emails", "Method"])["Share"]
    for kind, sets in {"phishing": ("Real, 2021 to 2026", "Written by a program", "Written by an AI"),
                       "ordinary": ("Real, 2021 to 2026", "Written by a program")}.items():
        for name in sets:
            rows[kind, name] = [table[kind, name, "Model"], table[kind, name, "Keyword rule"]]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.4), facecolor=WHITE, layout="constrained")
    titles = {"phishing": "Phishing caught (more is better)", "ordinary": "Honest mail flagged (less is better)"}
    for ax, (kind, title) in zip(axes, titles.items()):
        names = [name for k, name in rows if k == kind]
        for i, name in enumerate(names):
            for value, shift, colour, label in zip(rows[kind, name], (-0.19, 0.19), (ACCENT, PURPLE), ("The model", "Counting warning words")):
                ax.barh(i + shift, 100 * value, 0.36, color=colour, label=label if i == 0 else None)
                ax.text(100 * value + 1.5, i + shift, f"{100 * value:.0f}%", va="center", color=NAVY, fontsize=10)
        ax.set(xlim=(0, 115), yticks=range(len(names)), yticklabels=names, xticks=[0, 50, 100], xticklabels=["0%", "50%", "100%"], facecolor=WHITE)
        ax.set_ylim(3.6, -0.6)
        ax.set_title(title, loc="left", fontsize=12, fontweight="bold", color=NAVY)
        ax.tick_params(colors=NAVY, length=0, labelsize=10)
        ax.grid(axis="x", color=GRID)
        ax.set_axisbelow(True)
        ax.spines[:].set_visible(False)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper left", ncols=2, frameon=False, fontsize=10)
    fig.savefig(path, dpi=200)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--develop", action="store_true")
    options = parser.parse_args()
    RESULTS.mkdir(exist_ok=True)
    data = training()
    counts, names = count(data)
    table, levels = develop(data, counts, names)
    print(data.groupby(["kind", "source"]).size().to_string(), "\n\n", table.round(3).to_string(index=False), "\n\n", levels)
    model = fit(counts, names, data["kind"].to_numpy(), data["source"].to_numpy())
    export(model, levels)
    top = sorted(model.weights, key=model.weights.get)
    print(len(top), "words\nphishing:", top[:-41:-1], "\nordinary:", top[:40])
    if options.develop:
        return
    table.round(3).to_csv(RESULTS / "development.csv", index=False)
    results, every = test(levels)
    plot(table, results, SITE_FIGURE)
    links, signs, rule = test_links()
    results.round(3).to_csv(RESULTS / "test.csv", index=False)
    links.round(3).to_csv(RESULTS / "link-model.csv", index=False)
    signs.round(4).to_csv(RESULTS / "link-signs.csv", index=False)
    every[["set", "kind", "year", "verdict", "total", "keywords"]].round(3).to_csv(DATA / "scored.csv", index=False)
    every.to_pickle(DATA / "scored.pkl")
    print("\n", results.round(3).to_string(index=False), "\n\n", links.round(3).to_string(index=False), "\n\n", signs.round(4).to_string(index=False), f"\n\nOne rule: {rule:.3%}")


if __name__ == "__main__":
    main()
