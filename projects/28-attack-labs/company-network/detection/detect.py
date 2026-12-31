"""Run the Sigma rules over a recorded day and return the alerts an analyst would see.

pySigma turns each rule into an SQLite query, so the rules stay in the standard
format and could be converted for Splunk, Elastic or another SIEM instead.

    python detect.py days/<name>.json.gz
"""
import gzip
import json
import re
import sqlite3
import sys
from pathlib import Path

from sigma.backends.sqlite import sqliteBackend
from sigma.collection import SigmaCollection
from sigma.correlations import SigmaCorrelationRule
from sigma.processing.pipeline import ProcessingPipeline

HERE = Path(__file__).parent
SPEED = 120  # the lab plays a day this many times faster than life
QUIET = 3600  # a rule that keeps firing about the same thing alerts once an hour

SOURCES = {  # Sigma log source -> the lab's log
    "web": {"category": "webserver"},
    "ssh": {"product": "linux", "service": "sshd"},
    "process": {"product": "linux", "category": "process_creation"},
    "file": {"product": "linux", "category": "file_access"},
    "network": {"category": "firewall"},
}
LEVELS = ["low", "medium", "high", "critical"]


def load_day(path: Path) -> dict:
    with gzip.open(path, "rt") as handle:
        return json.load(handle)


def backend_for(addresses: dict[str, list[str]]) -> sqliteBackend:
    """Point each rule at its log, and fill in the addresses this company knows."""
    pipeline = ProcessingPipeline.from_dict({
        "name": "Apex lab", "priority": 10,
        "vars": {"admin_addresses": addresses["home"], "portal_addresses": addresses["portal"]},
        "transformations": [{"id": "addresses", "type": "value_placeholders"}] + [
            {"id": name, "type": "set_state", "key": "table", "val": name,
             "rule_conditions": [{"type": "logsource", **source}]}
            for name, source in SOURCES.items()],
    })
    return sqliteBackend(pipeline, timestamp_field="time", timestamp_format="unix",
                         event_id_field="id", collate_nocase=True)


def database(events: list[dict]) -> sqlite3.Connection:
    """One table of every event, and one view of it for each log."""
    columns = sorted({key for event in events for key in event} | {"dst_port"})
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.create_function("regexp", 2, lambda pattern, text: text is not None and bool(re.search(pattern, str(text))))
    quoted = ", ".join(f'"{column}"' for column in columns)
    db.execute(f"CREATE TABLE events (id INTEGER PRIMARY KEY, time REAL, {quoted})")
    start = events[0]["ts"]
    db.executemany(
        f"INSERT INTO events VALUES (?, ?, {', '.join('?' * len(columns))})",
        [(i, (event["ts"] - start) * SPEED, *(event.get(column) for column in columns))
         for i, event in enumerate(events)])
    for name in SOURCES:
        db.execute(f"CREATE VIEW {name} AS SELECT * FROM events WHERE source = '{name}'")
    return db


def subject(event: dict) -> str:
    """Whom an alert is about: the login session, or else the address."""
    return event.get("session") or event.get("c-ip") or event.get("src_ip") or ""


def find_alerts(day: dict, rules: Path = HERE / "rules") -> list[dict]:
    events, backend = day["events"], backend_for(day["addresses"])
    collection = SigmaCollection.load_ruleset([rules])
    if collection.errors:
        raise ValueError(collection.errors)
    db, alerts = database(events), []
    # Counting rules go last, because they build on the rules they count.
    for rule in sorted(collection.rules, key=lambda rule: isinstance(rule, SigmaCorrelationRule)):
        level = str(rule.level.name).lower()
        counts_others = isinstance(rule, SigmaCorrelationRule)
        queries = backend.convert_correlation_rule(rule) if counts_others else backend.convert_rule(rule)
        for query in queries if level in LEVELS else []:
            hits = []
            for row in db.execute(query):
                if "event_ids" in row.keys():
                    ids = [int(i.split(":")[-1]) for i in json.loads(row["event_ids"])]
                    hits.append((row["window_end"], ids))
                else:
                    hits.append((row["time"], [row["id"]]))
            open_alerts: dict[str, dict] = {}
            for time, ids in sorted(hits):
                about = subject(events[ids[0]])
                alert = open_alerts.get(about)
                if alert is None or time - alert["time"] > QUIET:
                    alert = open_alerts[about] = {"rule": rule.name, "level": level, "time": time, "events": set()}
                    alerts.append(alert)
                alert["events"].update(ids)
    return sorted(alerts, key=lambda alert: alert["time"])


if __name__ == "__main__":
    recorded = load_day(Path(sys.argv[1]))
    for alert in find_alerts(recorded):
        first = recorded["events"][min(alert["events"])]
        detail = first.get("CommandLine") or first.get("cs-username") or first.get("cs-uri-query") or subject(first)
        clock = f"{int(alert['time'] // 3600)}h{int(alert['time'] % 3600 // 60):02}"
        print(f"{clock}  {alert['level']:8}  {alert['rule']:26}  {detail[:90]}")
