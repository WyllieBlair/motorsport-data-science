"""Real attacks: read days from the CyberLab honeynet dataset in the same form as this honeypot's own log.

Sedlar, Kren, Štefanič Južnič and Volk (2020), https://doi.org/10.5281/zenodo.3687527, CC BY 4.0. About 50 Cowrie
honeypots at universities and companies in the EU and US recorded it. Addresses were already replaced with codes.
"""

import gzip
import json
import re
import time
import urllib.request
from pathlib import Path
from urllib.error import HTTPError

DATA = Path(__file__).parent / "data" / "cyberlab"
FILE = "https://zenodo.org/api/records/3687527/files/cyberlab_{day}.json.gz/content"


def fetch(day: str) -> Path:
    """Download one day once. Zenodo allows few downloads a minute, so wait and try again when it says so."""
    path = DATA / f"{day}.json.gz"
    for attempt in range(10):
        if path.exists():
            return path
        try:
            with urllib.request.urlopen(FILE.format(day=day), timeout=120) as answer:
                content = answer.read()
            DATA.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        except HTTPError as error:
            if error.code != 429 or attempt == 9:
                raise
            time.sleep(70)
    return path


def convert(entry: dict) -> dict | None:
    """One Cowrie entry as one of ours, or None for a kind we don't record."""
    kind = entry["eventid"].removeprefix("cowrie.")
    found = {"time": entry["timestamp"], "session": entry["session_id"], "source": entry["src_ip_identifier"], "place": entry["dst_host_identifier"]}
    if kind == "session.connect":
        return found | {"event": "connect", "service": entry["protocol"]}
    if kind in ("login.success", "login.failed"):
        return found | {"event": "login", "user": entry["username"], "password": entry["password"], "worked": kind == "login.success"}
    if kind == "command.input":
        return found | {"event": "command", "text": entry["message"].removeprefix("CMD: ")}
    if kind == "direct-tcpip.request":
        port = re.search(r" to \S+:(\d+) from ", entry["message"])
        return found | {"event": "relay", "port": int(port[1]) if port else None}
    return found | {"event": "end", "seconds": entry["duration"]} if kind == "session.closed" else None


def read_day(day: str) -> list[dict]:
    with gzip.open(fetch(day), "rt", encoding="utf-8") as file:
        sessions = json.load(file)
    events = []
    for session in sessions:
        for entries in session.values():
            found = [event for event in map(convert, entries) if event]
            service = next((e["service"] for e in found if e["event"] == "connect"), "unknown")
            events += [event | {"service": service} for event in found]
    return events
