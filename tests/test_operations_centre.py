"""Runs the operations centre's JavaScript checks, and checks the write-up against the saved results."""

import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT = Path(__file__).parents[1] / "projects" / "26-operations-centre"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_operations_centre_engine():
    run = subprocess.run(["node", "--test", str(PROJECT / "engine.test.mjs")], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr


def test_write_up_matches_the_saved_shifts():
    text = (PROJECT / "README.md").read_text(encoding="utf-8")
    shifts = pd.read_csv(PROJECT / "results" / "shifts.csv")
    assert shifts["shift"].nunique() == 500
    names = {"arrival": "Oldest first", "severity": "Most serious rule first", "model": "Ranking model"}
    for (load, order), rows in shifts[shifts["order"].isin(names)].groupby(["load", "order"]):
        lost, minutes = (rows["reached"] >= 4).sum(), rows["minutes from entry to finding it"]
        row = f"| {names[order]} | {minutes.median():.0f} min | {minutes.mean():.0f} min | {lost} of 500 |"
        usual, _, busy = text.partition("| Usual day ")[2].partition("| Busy day ")
        assert row in (usual if load == "usual" else busy), row


def load(name: str):
    sys.path.insert(0, str(PROJECT))
    try:
        return importlib.import_module(name)
    finally:
        sys.path.remove(str(PROJECT))


def raw(t: float, rule: str, ends=(), machine="172.16.0.1", text="", about="machine", person=None) -> dict:
    return {"t": t, "rule": rule, "level": 5, "machine": machine, "ends": list(ends), "text": text, "person": person, "about": about}


def test_real_alerts_are_marked_by_what_they_name_not_only_by_time():
    aitads = load("aitads")
    names = [*aitads.BREAK_IN, "service_stop", "dnsteal"]
    when = {name: (1000 + 100 * i, 1100 + 100 * i) for i, name in enumerate(names)}
    shared, web = "172.16.0.9", "172.16.0.1"  # staff working from home share the first address with the attacker
    tunnel = "query[A] 3x6-.12-.c0Maj.customers.xlsx.bad.biz from 172.16.0.5"
    alerts = [raw(10, "AMiner: High entropy in DNS domain.", text=tunnel), raw(20, "Dovecot Authentication Success."),
              raw(1010, "ET SCAN Possible Nmap User-Agent Observed", ["203.0.113.7", web], text="Nmap"),
              raw(1020, "Web server 400 error code.", ["203.0.113.7"]), raw(1030, "Dovecot Authentication Success."),
              raw(1305, "ET SCAN Possible Nmap User-Agent Observed", [shared, web], shared, "Nmap"),
              raw(1310, "Multiple web server 400 error codes from same source ip.", [shared]),
              raw(1320, "SURICATA TLS invalid record/traffic", [shared, "198.51.100.2"], shared),
              raw(1650, "Successful sudo to ROOT executed."), raw(1650, "Successful sudo to ROOT executed.", machine="172.16.0.2"),
              raw(3000, "Web server 400 error code.", ["203.0.113.7"])]
    aitads.label(alerts, when)
    assert [a["kind"] for a in alerts] == ["theft", None, "break-in", "break-in", None, "break-in", "break-in", None, "break-in", None, None]
    assert [a["timed"] for a in alerts] == [False, False, *[True] * 8, False]


def test_repeats_are_one_alert_for_150_minutes():
    aitads = load("aitads")
    alerts = [raw(t, "Web server 400 error code.", ["203.0.113.7"], about="address") | {"kind": kind, "timed": False}
              for t, kind in ((0, None), (60, "break-in"), (aitads.QUIET - 1, None), (aitads.QUIET, None))]
    first, second = aitads.group(alerts)
    assert (first["size"], first["first"], first["thing"]) == (3, {"break-in": 60}, "203.0.113.7")
    assert (second["size"], second["first"]) == (1, {})


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_real_alerts_get_the_same_facts_as_the_page_gives():
    """Run simulated shifts through the Python used for the real alerts, and compare with the page's own JavaScript."""
    real, engine = load("real"), (PROJECT.parents[1] / "docs" / "operations-centre").as_uri()
    script = f"""import {{RULES,runShift,queue}} from '{engine}/engine.js';import {{person}} from '{engine}/company.js';
      console.log(JSON.stringify(['a','b','c'].map(s=>{{const w=runShift(s,[],{{story:'invoice'}});return queue(w,480,null,'arrival').map(a=>({{
      t:a.t*60,rule:a.rule,thing:a[RULES[a.rule].about],level:[0,3,7,12][RULES[a.rule].severity],machine:a.machine,
      person:person[a.person]?.service?null:a.person,address:a.address,first:{{}},timed:false,x:a.x}}))}})))"""
    shifts = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout)
    features = json.loads(real.MODEL.read_text())["features"]
    same = [features.index(f) for f in ("severity", "other rules, same machine", "other rules, same person", "other rules, same address", "worst nearby")]
    probes, real.PROBES = real.PROBES, {"webProbe"}
    try:
        for alerts in shifts:
            start = {"t": 0, "rule": "none", "thing": None, "level": 0, "machine": None, "person": None, "address": None, "first": {}, "timed": False}
            day = real.Day([start | {"t": -1}, *alerts], 0, features)
            for i, alert in enumerate(alerts):
                facts = day.facts(i, 480 * 60)
                assert [facts[f] for f in same] == [alert["x"][f] for f in same], alert["rule"]
    finally:
        real.PROBES = probes


def test_write_up_matches_the_real_alert_results():
    text = (PROJECT / "README.md").read_text(encoding="utf-8")
    results, counts, checks = (pd.read_csv(PROJECT / "results" / f"real-{name}.csv") for name in ("alerts", "counts", "checks"))
    names = {"severity": "Most serious first", "model": "This page's model, unchanged",
             "relearned": "The same model, relearned on the other seven networks", "rare": "Rarest rule first"}
    for order, name in names.items():
        rows = results[results["order"] == order]
        assert f"| {name} | {rows['break-in'].mean():.2f} | {rows['minutes'].median():.0f} min | {rows['before control'].sum()} of 8 |" in text
    table = results.pivot(index="company", columns="order", values="break-in")
    assert (table["model"] > table["severity"]).all() and (table["rare"] > table["model"]).all()
    assert results.groupby("order")["theft"].mean().max() < 0.16
    timed = results.groupby("order")["published times"].mean()
    assert f"{timed['severity']:.2f}, {timed['model']:.2f} and {timed['rare']:.2f}" in text
    mean = checks.set_index("check")["mean"]
    assert f"from {table['model'].mean():.2f} to {mean["Page's model without 'how often the rule is wrong'"]:.2f}" in text
    assert f"it scores {mean["Page's model without 'other rules, same address'"]:.2f}" in text
    assert f"severity order to {mean["Most serious first, AMiner's alerts at the top"]:.2f}" in text
    assert f"A random order would score {mean['Any order at all']:.2f}" in text
    aside = counts["inside the published times, but neither"].sum()
    outside = counts["theft"].sum() - (counts["inside the published times"].sum() - aside - counts["break-in"].sum())
    assert f"{aside:,} had nothing" in text and f"{outside:,} of its {counts['theft'].sum():,} alerts" in text
