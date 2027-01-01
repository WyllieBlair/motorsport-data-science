"""Run the honeypot's analysis on real attacks: eight days recorded by other people's honeypots.

Usage: python real.py

The first run downloads about 300 MB, slowly, because Zenodo limits downloads. After that it takes about two minutes. See cyberlab.py for the source.
"""

import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from attacks import GOALS, OUTCOMES, goals, shared_passwords, visits
from cyberlab import read_day
from decoy_shell import Shell

from racelab.charts import DARK, INK, PAPER

HERE = Path(__file__).parent
RESULTS = HERE / "results"
FIGURE = HERE.parents[1] / "docs" / "assets" / "honeypot-attacks.png"
# The 15th of each month. The goal rules were written on the first three, then tested on kinds of command that first
# appear in the next three, corrected, and tested once more on those that first appear in the last two.
WRITING, FIRST_TEST, SECOND_TEST = ["2019-06-15", "2019-08-15", "2019-09-15"], ["2019-10-15", "2019-11-15", "2019-12-15"], ["2020-01-15", "2020-02-15"]
COMMON = 100  # addresses that must have tried a password before it is listed
BOT = "/var/tmp/.var03522123"  # a file only one program is known to write


def kind(command: str) -> str:
    """A command without the parts that change every time, such as addresses, passwords and random names."""
    text = re.sub(r"[A-Za-z0-9+/=]{60,}", "<text>", command.strip())
    text = re.sub(r"\d+\.\d+\.\d+\.\d+", "<address>", text)
    text = re.sub(r"(\\x\w\w){15,}", "<bytes>", text)
    text = re.sub(r'echo "\S+ .*" > /tmp/up.txt', 'echo "<user> <password>" > /tmp/up.txt', text)
    text = re.sub(r'echo "\w+:.*"\s*\|\s*chpasswd', 'echo "<user>:<password>"|chpasswd', text)
    text = re.sub(r'echo (-e )?".*"\|passwd', lambda m: f'echo {m[1] or ""}"<passwords>"|passwd', text)
    text = re.sub(r"\b[a-z0-9]{26}\b", "<name>", text)
    text = re.sub(r"\b(?=\w*[a-z])(?=\w*[A-Z])[A-Za-z0-9]{8}\b(?=[ ;]|$)", "<name>", text)
    text = re.sub(r"https?://[\w-]*[A-Za-z][\w.-]+", "http://<site>", text)
    return re.sub(r"(/system scheduler add).*", r"\1 ...", text, flags=re.S)


def check(days: dict[str, list[dict]]) -> list[dict]:
    """Compare the rules with labels an AI assistant wrote before their answers were seen."""
    first_seen: dict[str, tuple[str, str]] = {}
    for name, group in days.items():
        for event in group:
            if event["event"] == "command" and event["service"] == "ssh" and event["text"].strip():
                first_seen.setdefault(kind(event["text"]), (name, event["text"]))
    with (HERE / "labels.csv").open(encoding="utf-8", newline="") as file:
        labels = list(csv.DictReader(file))
    rows = []
    for test in ("First test", "Second test"):
        wanted = {row["Kind"]: set(filter(None, row["Goals"].split("; "))) for row in labels if row["Test"] == test}
        found = {text: example for text, (name, example) in first_seen.items() if name == test}
        assert wanted.keys() == found.keys(), (test, wanted.keys() ^ found.keys())
        rows.append({"Test": test, "Kinds": len(wanted), "RightNow": sum(set(goals(found[k])) == want for k, want in wanted.items())})
    return rows


def plot(outcomes: list[dict], path: Path = FIGURE) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.9), sharey=True, layout="constrained")
    names = [row["Outcome"] for row in outcomes]
    for ax, column, title in ((axes[0], "VisitShare", "Share of visits"), (axes[1], "AddressShare", "Share of addresses")):
        values = [row[column] for row in outcomes]
        ax.barh(names, values, 0.6, color=DARK)
        for y, value in enumerate(values):
            ax.text(value + 0.015, y, f"{value:.1%}" if value < 0.1 else f"{value:.0%}", va="center", color=INK, fontsize=11)
        ax.set_title(title, loc="left", color=INK, fontsize=12, fontweight="bold")
        ax.set_xlim(0, 0.65)
        ax.set_xticks([])
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, colors=INK, labelsize=11)
    axes[0].invert_yaxis()
    fig.savefig(path, dpi=200, facecolor=PAPER)
    plt.close(fig)


def save(name: str, rows: list[dict]) -> None:
    with (RESULTS / f"{name}.csv").open("w", newline="", encoding="utf-8") as file:
        table = csv.DictWriter(file, rows[0], lineterminator="\n")
        table.writeheader()
        table.writerows(rows)
    print(f"\n{name}")
    for row in rows:
        print("  ", *row.values(), sep="  ")


def main() -> None:
    groups = {name: [event for day in group for event in read_day(day)]
              for name, group in (("Writing", WRITING), ("First test", FIRST_TEST), ("Second test", SECOND_TEST))}
    events = [event for group in groups.values() for event in group if event["service"] == "ssh"]
    seen = visits(events)
    furthest = defaultdict(int)
    for visit in seen:
        furthest[visit["source"]] = max(furthest[visit["source"]], OUTCOMES.index(visit["outcome"]))
    by_visit, by_address = Counter(v["outcome"] for v in seen), Counter(OUTCOMES[i] for i in furthest.values())
    outcomes = [{"Outcome": name, "Visits": by_visit[name], "VisitShare": round(by_visit[name] / len(seen), 4),
                 "Addresses": by_address[name], "AddressShare": round(by_address[name] / len(furthest), 4)} for name in OUTCOMES]
    print(f"{len(seen)} SSH visits from {len(furthest)} addresses to {len({e['place'] for e in events})} honeypots")
    save("real-outcomes", outcomes)

    gave = [v for v in seen if v["commands"]]
    bots = [v for v in gave if any(BOT in c for c in v["commands"])]
    save("real-goals", [{"Goal": g["name"], "Visits": sum(g["name"] in v["goals"] for v in gave),
                         "Addresses": len({v["source"] for v in gave if g["name"] in v["goals"]})} for g in GOALS])
    print(f"{len(gave)} visits from {len({v['source'] for v in gave})} addresses gave commands; "
          f"{len(bots)} visits from {len({v['source'] for v in bots})} addresses were one program")

    ports = Counter(e["port"] for e in events if e["event"] == "relay")
    users = defaultdict(set)
    for event in events:
        if event["event"] == "relay":
            users[event["port"]].add(event["source"])
    save("real-relays", [{"Port": port, "Requests": n, "Addresses": len(users[port])} for port, n in ports.most_common(10)])
    save("real-passwords", [{"Password": word, "Addresses": n} for word, n in shared_passwords(events, COMMON)[:20]])
    save("rule-check", check(groups))

    unknown = total = 0
    for visit in gave:
        shell = Shell()
        for command in visit["commands"]:
            total += 1
            unknown += "command not found" in shell.answer(command)
            shell.closed = False
    print(f"\nThe pretend shell didn't know a command in {unknown} of {total} lines")
    plot(outcomes)


if __name__ == "__main__":
    main()
