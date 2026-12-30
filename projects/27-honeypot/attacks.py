"""Turn the honeypot's log into visits, and say what each visitor was after.

    python attacks.py data/logs     # a report on your own log
"""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

GOALS = json.loads((Path(__file__).parents[2] / "docs" / "honeypot" / "goals.json").read_text(encoding="utf-8"))
SIGNS = {goal["name"]: re.compile("|".join(goal["signs"])) for goal in GOALS}
OUTCOMES = ["Left without trying a password", "Guessed and left", "Got in and did nothing", "Asked to pass traffic on", "Gave commands"]
SHARED_BY = 5  # a password is only shown if this many addresses tried it: a rarer one may be a real person's


def goals(command: str) -> list[str]:
    """What a command is for. Most lines have more than one part, so they can have more than one goal."""
    return [name for name, sign in SIGNS.items() if sign.search(command)]


def read(folder: Path) -> list[dict]:
    return [json.loads(line) for path in sorted(folder.glob("*.jsonl")) for line in path.read_text(encoding="utf-8").splitlines()]


def visits(events: list[dict]) -> list[dict]:
    """One entry per connection: how far it got and what it was after."""
    grouped = defaultdict(list)
    for event in events:
        if "session" in event:  # the note that the log is full has none
            grouped[event["session"]].append(event)
    found = []
    for session, parts in grouped.items():
        logins = [e for e in parts if e["event"] == "login"]
        commands = [e["text"] for e in parts if e["event"] == "command"]
        if commands:
            outcome = 4
        elif any(e["event"] == "relay" for e in parts):
            outcome = 3
        else:
            outcome = 2 if any(e["worked"] for e in logins) else 1 if logins else 0
        found.append({"session": session, "service": parts[0]["service"], "source": parts[0]["source"], "outcome": OUTCOMES[outcome],
                      "logins": len(logins), "commands": commands, "goals": sorted({g for c in commands for g in goals(c)})})
    return found


def shared_passwords(events: list[dict], needed: int = SHARED_BY) -> list[tuple[str, int]]:
    """Passwords by how many addresses tried them, leaving out the ones few did."""
    tried = defaultdict(set)
    for event in events:
        if event["event"] == "login":
            tried[event["password"]].add(event["source"])
    return sorted(((word, len(who)) for word, who in tried.items() if len(who) >= needed), key=lambda pair: (-pair[1], pair[0]))


def report(events: list[dict]) -> str:
    found = visits(events)
    ssh = [v for v in found if v["service"] == "ssh"]
    outcomes, wanted = Counter(v["outcome"] for v in ssh), Counter(g for v in ssh for g in v["goals"])
    paths = Counter(e.get("path", "not a web request") for e in events if e["event"] == "request")
    lines = [f"{len(found)} visits from {len({v['source'] for v in found})} addresses", "", "How far SSH visitors got"]
    lines += [f"  {outcomes[name]:6}  {name}" for name in OUTCOMES]
    lines += ["", "What those who gave commands were after"] + [f"  {wanted[g['name']]:6}  {g['name']}" for g in GOALS]
    lines += ["", f"Passwords tried from at least {SHARED_BY} addresses"] + [f"  {n:6}  {word!r}" for word, n in shared_passwords(events)[:15]]
    lines += ["", "Web pages asked for"] + [f"  {n:6}  {path!r}" for path, n in paths.most_common(15)]  # !r keeps control characters harmless
    if any(e["event"] == "log-full" for e in events):
        lines += ["", "The log reached its daily limit, so some visits are missing."]
    return "\n".join(lines)


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "data" / "logs"
    log = read(folder)
    print(report(log) if log else f"No visits recorded in {folder} yet")
