"""Compare the alerts with what really happened, step by step.

    python score.py pack <lab output folder> <attack> <mode> <days/name.json.gz>
    python score.py                                   # score every day, write results.json

The truth comes from where each event started, never from the rules: everything
the attacker's address did, and every session opened from inside its sessions.
"""
import gzip
import json
import sys
from pathlib import Path

from detect import HERE, find_alerts, load_day

STEPS = {
    "scan": "Scan the portal's ports",
    "login": "Get past the login",
    "dump": "Read the password hashes",
    "crack": "Crack them",
    "shell": "Log in to the portal server",
    "code": "Run commands on the portal server",
    "move": "Log in to the internal server",
    "look": "Look around there",
    "root": "Become root",
    "steal": "Open the customer database",
}


def attack_steps(day: dict) -> dict[int, str]:
    """Which events belong to the attack, and to which step of it."""
    events, attackers = day["events"], set(day["addresses"]["attacker"])
    portal = set(day["addresses"]["portal"])
    sessions, ports, steps = set(), set(), {}
    for event in events:
        # Staff never go from the portal to the intranet, so any login that way is the attacker's.
        inside = event["host"] == "intranet" and event.get("src_ip") in portal
        if event["source"] == "ssh" and (event["src_ip"] in attackers or inside):
            sessions.add(event["session"])
            ports.add((event["src_ip"], event["src_port"]))
    for i, event in enumerate(events):
        kind, outside = event["source"], attackers & {event.get("c-ip"), event.get("src_ip")}
        if kind == "web" and outside:
            steps[i] = "dump" if event["cs-uri-stem"] == "/directory" else "login"
        elif kind == "network" and outside:
            steps[i] = "scan"
        elif kind == "network" and (event["src_ip"], event["src_port"]) in ports:
            steps[i] = "move"
        elif event.get("session") in sessions:
            if kind == "ssh":
                steps[i] = "shell" if event["host"] == "portal" else "move"
            elif event["host"] == "portal":
                steps[i] = "code"
            elif kind == "file" and event["TargetFilename"].endswith("customers.db") and event["outcome"] == "opened":
                steps[i] = "steal"
            else:
                steps[i] = "root" if event["EffectiveUser"] == "root" else "look"
    return steps


def score_day(day: dict) -> dict:
    truth, alerts = attack_steps(day), find_alerts(day)
    done = {step for step in truth.values()}
    refused = any(truth.get(i) == "scan" and e["state"] == "refused" for i, e in enumerate(day["events"]))
    if not refused:  # it only used the ports it needed, so there was no scan
        done.discard("scan")
    if "code" in done and "dump" in done:
        done.add("crack")  # happens on the attacker's own machine, so nothing here can record it
    caught: dict[str, list[str]] = {}
    false_alarms = []
    for alert in alerts:
        steps = {truth[i] for i in alert["events"] if i in truth}
        for step in steps & done:
            caught.setdefault(step, []).append(alert["rule"])
        if not steps:
            false_alarms.append([alert["rule"], alert["level"]])
    first = min((i for i in truth), default=None)
    return {
        "attack": day["attack"], "mode": day["mode"], "events": len(day["events"]), "alerts": len(alerts),
        "reached_data": "steal" in done,
        "steps": {step: sorted(set(caught.get(step, []))) for step in STEPS if step in done},
        "false_alarms": false_alarms,
        "attack_events": len(truth) if first is not None else 0,
    }


def pack(folder: Path, attack: str, mode: str, target: Path) -> None:
    """Keep a day's log small and tidy enough to live in the repository."""
    events = [json.loads(line) for line in (folder / "events.jsonl").read_text().splitlines()]
    events.sort(key=lambda event: event["ts"])
    start = events[0]["ts"]
    for event in events:
        event["ts"] = round(event["ts"] - start, 3)
    addresses = {who: text.split() for who, text in json.loads((folder / "addresses.json").read_text()).items()}
    day = {"attack": attack, "mode": mode, "addresses": addresses, "events": events}
    target.parent.mkdir(exist_ok=True)
    # No timestamp in the gzip header, so packing the same day twice gives the same file.
    target.write_bytes(gzip.compress(json.dumps(day, separators=(",", ":")).encode(), mtime=0))


def main() -> None:
    if sys.argv[1:2] == ["pack"]:
        folder, attack, mode, target = sys.argv[2:6]
        pack(Path(folder), attack, mode, Path(target))
        return
    results = {path.name.split(".")[0]: score_day(load_day(path)) for path in sorted((HERE / "days").glob("*.json.gz"))}
    (HERE / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    for name, day in results.items():
        steps = "  ".join(f"{step}{'+' if rules else '-'}" for step, rules in day["steps"].items())
        print(f"{name:14} {day['events']:4} events  {len(day['false_alarms']):2} false  {steps}")


if __name__ == "__main__":
    main()
