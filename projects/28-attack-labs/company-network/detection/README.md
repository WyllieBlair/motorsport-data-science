# Catching the attack

The [company network lab](../README.md) builds a small company, breaks into it,
and shows that fixing five weak settings stops the same break-in. That answers
"could this happen". This folder answers the next question a security team asks:
**if it did happen, would we see it?**

To find out, I added logging to the lab, wrote detection rules in the standard
[Sigma](https://sigmahq.io/) format, and then played ordinary working days with
the attack hidden somewhere inside one of them. The rules are judged on two
things that always pull against each other: how much of the attack they catch,
and how often they cry wolf on a normal day.

## What's here

| Path | What it is |
|---|---|
| `rules/` | the detection rules, in Sigma format (one `.yml` per rule) |
| `detect.py` | turns the rules into SQLite queries with pySigma and runs them over a recorded day |
| `score.py` | compares the alerts with what the attacker really did, step by step |
| `days/` | fifteen recorded days: `hit-*` carry the attack, `clean-*` are quiet, `hclean-*`/`hard-*` are the hardened build |
| `results.json` | the measured results, rebuilt by `score.py` |

## Run it

```bash
pip install -r requirements.txt
python score.py                 # score every recorded day
python detect.py days/hit-01.json.gz   # the alerts an analyst would see for one day
```

Recording a fresh day needs Docker and is done from the lab with
[`run_watched.sh`](../lab/run_watched.sh). The test
`tests/test_intrusion_detection.py` checks the committed days and needs no Docker.

## How the logging works

Each host sends one JSON event per thing that happens — a web request, an SSH
login, a program starting, a guarded file being opened — to a separate log
server the moment it happens, so an intruder who takes over a host cannot erase
the record of how they got in. A network watcher sits beside each host, in its
own container, and notes every connection attempt. On a real server this is the
job of an access log, `auditd` and a firewall log; here it is a few small Python
programs, because the lab's images are built from Python packages only and
cannot install those tools. The field names follow the usual conventions
(`c-ip`, `cs-uri-stem`, `Image`, `CommandLine`, `TargetFilename`) so the Sigma
rules are the ordinary ones, not invented for this lab.

## Why Sigma

Sigma is a vendor-neutral way to write a detection rule once and convert it for
whichever system reads the logs. pySigma converts these rules to SQLite queries
so the whole thing runs offline in this repository, but the same rules would
convert for Splunk, Elastic or Microsoft Sentinel without being rewritten. Each
rule carries its [MITRE ATT&CK](https://attack.mitre.org/) technique and an
honest list of what might trip it by mistake.
