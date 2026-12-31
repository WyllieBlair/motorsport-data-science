# The Apex Pit Systems lab

A small, deliberately insecure company network, built to be broken into and then
fixed. "Apex Pit Systems" and all of its staff and customers are invented. See
the full write-up in [the project README](../README.md).

Everything runs in local Docker containers on two `internal` networks, so no
attack traffic ever leaves the lab.

```
  attacker --[ edge ]-- portal --[ corp ]-- intranet
```

## Run it

```bash
./run.sh vuln        # build the network, run the attack chain (it succeeds)
./run.sh hardened    # apply the fixes, run the same attack (it is stopped)
```

Each run builds the images, starts the network, runs the attack from the
attacker container, copies the log to `../evidence/`, and tears everything down.
You need Docker with the Compose plugin and, the first time, internet access to
PyPI to build the images.

## What's here

| Path | What it is |
|---|---|
| `docker-compose.yml` | the two servers, the attacker, and the two internal networks |
| `portal/` | the public web tier: a SQL-injectable staff portal + an SSH account |
| `intranet/` | the internal server: SSH, the root-only customer database, the SUID privesc |
| `attacker/` | `scan.py` (port scanner), `exploit.py` (the full chain), `verify.py` (defender check) |
| `common/sshsrv.py` | the small SSH service both servers run |
| `common/ship.py`, `common/watch.py` | send log events to the log server; watch a command's programs and file reads |
| `logs/`, `staff/` | the log server and network watcher; the program that plays an ordinary working day |
| `docker-compose.watch.yml`, `run_watched.sh` | add logging, watchers and staff on top of the base lab, and record a day |

`MODE=vuln` (default) or `MODE=hardened` switches every host between the
original holes and the fixed build. The evidence from a real run of both is in
[`../evidence/`](../evidence).
