"""Real detection tools: turn the AIT Alert Data Set into the alerts the operations centre ranks.

Landauer, Skopik and Wurzenberger (2024), https://doi.org/10.1145/3675741.3675748, data at https://zenodo.org/records/8263181,
CC BY 4.0. Wazuh, Suricata and AMiner watched eight small company networks for four to six days each while a script
played the staff and another played an attacker. The attacks are staged; the tools and their alerts are real.
"""

import csv
import hashlib
import io
import json
import re
import urllib.request
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

DATA = Path(__file__).parents[2] / "data" / "operations-centre"
FILES = {"ait_ads.zip": "43db6b1f0996e0024befd617706c50e9", "labels.csv": "60ff33796c77fd2136c4d1a4bc841bd9"}
URL = "https://zenodo.org/records/8263181/files/{}?download=1"
COMPANIES = ["fox", "harrison", "russellmitchell", "santos", "shaw", "wardbeck", "wheeler", "wilson"]
BREAK_IN = ["network_scans", "service_scans", "wpscan", "dirb", "webshell", "cracking", "reverse_shell", "privilege_escalation"]
QUIET = 150 * 60  # seconds before the same rule raises a new alert for the same thing, as in engine.js
ANOMALY = 5  # AMiner gives no severity, so it gets the level Wazuh gives an ordinary error

ADDRESS = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
SCANNER = re.compile(r"Nmap|WPScan")
TUNNEL = re.compile(r"\d+x\d+-\.\d+-\.\S*\.([\w-]+\.\w+)")  # how the stolen files look when hidden in website name lookups
NOISE = re.compile(r"SURICATA (TLS invalid (record/traffic|handshake message)|HTTP)|ET (INFO|DNS|POLICY|HUNTING)")  # staff browsing sets these off
SYSTEM = {"root", "www", "www-data", "nobody"}


def fetch() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    for name, md5 in FILES.items():
        path = DATA / name
        if not path.exists():
            with urllib.request.urlopen(urllib.request.Request(URL.format(name), headers={"User-Agent": "Mozilla/5.0"}), timeout=600) as answer:
                path.write_bytes(answer.read())
        if hashlib.md5(path.read_bytes()).hexdigest() != md5:
            raise ValueError(f"{name} is not the file that was tested")


def steps(company: str) -> dict[str, tuple[float, float]]:
    """When each attack step ran, as published."""
    with (DATA / "labels.csv").open(encoding="utf-8") as file:
        return {row["attack"]: (float(row["start"]), float(row["end"])) for row in csv.DictReader(file) if row["scenario"] == company}


def wazuh(line: dict) -> dict:
    """One Wazuh or Suricata alert. Wazuh reads Suricata's findings twice, so both copies get the same rule name."""
    data, rule, text = line.get("data", {}), line["rule"], line.get("full_log", "")
    found = data.get("alert")
    name = rule["description"]
    if found:
        name, text = found["signature"], json.dumps(data)
    elif rule["id"] in ("20100", "20101"):
        name = re.sub(r".*\[\d+:\d+:\d+\] (.*?) \[\*\*\].*", r"\1", text, flags=re.S)
    ends = [data.get("src_ip") or data.get("srcip"), data.get("dest_ip") or (data.get("dstip") or "").split(":")[0]]
    login = any("authentication" in group for group in rule["groups"]) or "pam" in rule["groups"]
    who = re.search(r"user=<([^>]+)>", text)
    person = who[1] if who else (data.get("dstuser") or data.get("srcuser"))
    return {"t": datetime.fromisoformat(line["@timestamp"]).timestamp(), "rule": name, "level": rule["level"],
            "machine": line["agent"]["ip"], "ends": [end for end in ends if end], "text": text,
            "person": None if person in SYSTEM or (person and ":" in person) else person,
            "about": "person" if login else "address" if ends[0] else "machine"}


def aminer(line: dict) -> dict:
    text = line["LogData"]["RawLogData"][0]
    who = re.search(r'acct="(\w[\w.-]*)"', text)
    return {"t": line["LogData"]["Timestamps"][0], "rule": line["AnalysisComponent"]["AnalysisComponentName"], "level": ANOMALY,
            "machine": line["AMiner"]["ID"], "ends": ADDRESS.findall(text), "text": text,
            "person": None if not who or who[1] in SYSTEM else who[1], "about": "machine"}


def read(company: str) -> list[dict]:
    raw = []
    with zipfile.ZipFile(DATA / "ait_ads.zip") as archive:
        for tool, convert in (("wazuh", wazuh), ("aminer", aminer)):
            with archive.open(f"{company}_{tool}.json") as file:
                raw += [convert(json.loads(line)) for line in io.TextIOWrapper(file, encoding="utf-8")]
    raw.sort(key=lambda alert: alert["t"])
    return raw


def label(raw: list[dict], when: dict[str, tuple[float, float]]) -> None:
    """Mark the alerts that show the attacker, by what each one names, and those inside the published times.

    The published labels are only times. An unrelated login during the attack would count as part of it, and the theft that
    ran for days before its published hour would count as harmless.
    """
    machines = {alert["machine"] for alert in raw}
    start, end = when["network_scans"][0], when["privilege_escalation"][1]
    during = [alert for alert in raw if start <= alert["t"] <= end]
    attacker = {alert["ends"][0] for alert in during if alert["ends"] and
                (SCANNER.search(alert["text"]) or alert["rule"].startswith("sshd: insecure connection attempt"))}
    outside, shared = attacker - machines, attacker & machines  # the staff's remote login server is the shared one
    shop = {alert["machine"] for alert in during if when["dirb"][0] <= alert["t"] <= when["dirb"][1] and alert["rule"].startswith("Multiple web")}
    domains = {found[1] for alert in raw if (found := TUNNEL.search(alert["text"]))}
    business = any(domain.endswith(".biz") for domain in domains)

    def inside(alert: dict, *names: str) -> bool:
        return any(name in when and when[name][0] <= alert["t"] <= when[name][1] for name in names)

    for alert in raw:
        ends = set(alert["ends"])
        intrusion = inside(alert, *BREAK_IN) and (
            bool(ends & outside)
            or bool(ends & shared) and not NOISE.search(alert["rule"] + (alert["text"] if alert["rule"].startswith("Multiple IDS") else ""))
            and (alert["machine"] not in shared or alert["rule"].startswith(("ET SCAN", "SURICATA")))
            or alert["machine"] in shop and inside(alert, "reverse_shell", "privilege_escalation")
            or alert["rule"].startswith("AMiner: CPU") and inside(alert, "cracking"))
        lookups = "Observed DNS Query to .biz" in alert["rule"] or "1:2027863:" in alert["text"]
        theft = (bool(TUNNEL.search(alert["text"])) or business and lookups and alert["t"] <= when["service_stop"][1]
                 or inside(alert, "service_stop") and "service_st" in alert["rule"])
        alert["kind"] = "break-in" if intrusion else "theft" if theft else None
        alert["timed"] = inside(alert, *when)


def group(raw: list[dict]) -> list[dict]:
    """Merge repeats the way the page does: one alert for each rule and thing it is about, until it has been open for 150 minutes."""
    machines, last, groups = {alert["machine"] for alert in raw}, {}, []
    for alert in raw:
        away = [end for end in alert["ends"] if end not in machines]
        address = next((end for end in away if not end.startswith(("10.", "192.168.", "172."))), away[0] if away else None)
        thing = {"address": address, "person": alert["person"], "machine": alert["machine"]}[alert["about"]] or alert["machine"]
        found = last.get((alert["rule"], thing))
        if not found or alert["t"] - found["t"] >= QUIET:
            found = last[alert["rule"], thing] = {"t": alert["t"], "rule": alert["rule"], "thing": thing, "level": alert["level"],
                                                  "machine": alert["machine"], "person": alert["person"], "address": address,
                                                  "size": 0, "first": {}, "timed": False}
            groups.append(found)
        found["size"] += 1
        found["level"] = max(found["level"], alert["level"])
        found["timed"] |= alert["timed"]
        if alert["kind"]:
            found["first"].setdefault(alert["kind"], alert["t"])
    return groups


def load(company: str) -> tuple[list[dict], dict[str, tuple[float, float]], dict[str, int]]:
    raw, when = read(company), steps(company)
    label(raw, when)
    counts = defaultdict(int)
    for alert in raw:
        counts["alerts"] += 1
        counts[alert["kind"] or "neither"] += 1
        counts["inside the published times"] += alert["timed"]
        counts["inside the published times, but neither"] += alert["timed"] and not alert["kind"]
    return group(raw), when, dict(counts)
