# Company network attack lab

_The full notes for one part of [Attack labs](../README.md)._

**Question:** could one SQL injection bug end with the whole customer list stolen?

**Answer:** yes. I built a small company network, broke into it, then fixed it and attacked it again. In the original build, 5 ordinary misconfigurations chained together — a SQL injection bug, md5 password hashes, two reused passwords, and a SUID interpreter — to carry an outside attacker from a public login box all the way to the customer database (8 customer records, worth £324,000 a year in the fictional data). After the fixes, the same scripted attack was stopped at the very first step.

Everything runs in isolated local containers. No attack traffic leaves the lab, and no real company, person or system is involved. The company, "Apex Pit Systems", and all of its staff and customers are invented.

## Why it matters

A break-in is often a chain of small, dull mistakes, each of which looks survivable on its own: a login that trusts user input, passwords stored with a weak hash, one person reusing a password, a file with the wrong permissions. This lab builds exactly that kind of network, walks the chain end to end, and then shows that fixing each link turns a full breach into a dead end.

## The network

Two server containers and an attacker box, on two isolated networks:

```
  attacker ──[ edge ]── portal ──[ corp ]── intranet
                         (DMZ)              (internal, holds the data)
```

- **portal** — the public staff portal (a small web app) and the admin's SSH account. It is the only thing the attacker can reach.
- **intranet** — the internal server. It holds the customer database, readable only by `root`, and is reachable *only* from the portal, never directly from the attacker.
- **attacker** — a box on the edge network with nothing but a port scanner, an HTTP client and an SSH library.

Both networks are marked `internal` in Docker, so no container can reach the internet. All of the traffic below stays between these containers.

## The attack, step by step

This is the real log from `./lab/run.sh vuln`, lightly trimmed. The full copy is in [`evidence/attack_vuln.txt`](evidence/attack_vuln.txt).

**1. Recon.** From the edge, the attacker can see the portal and nothing else:

```
portal       22/ssh, 80/http
intranet     no route (not visible from here)
```

**2. SQL injection.** The portal login builds its SQL query by pasting the form fields straight into a string. A username of `' OR 1=1 -- ` logs in without a password. The employee-search box has the same flaw, so a `UNION SELECT` reads the password-hash column of every employee:

```
login bypassed -> signed in as t.hughes (viewer)
UNION dump returned 4 password hashes:
    a.khan     dc2c3896d0001c59bdc78a2209371de0
    m.rossi    a98eee8d6656fce47002313a6d4785d5
    s.webb     bc86232a3cb611a10c08507dc697811a
    t.hughes   21ca4318f03e978629157d88ef647031
```

**3. Cracking.** The hashes are plain md5 of weak passwords. A 16-word list cracks all four in milliseconds:

```
m.rossi -> pitwall      s.webb -> redbull01
a.khan  -> Falcon99     t.hughes -> summer2023
```

**4. Password reuse → foothold.** The admin, Marco Rossi, uses his web password (`pitwall`) for his SSH account on the portal. That gives the attacker a real shell on the portal.

**5. Lateral movement + privilege escalation.** The internal server is not reachable from the attacker directly (the segmentation holds). But from the portal it is one hop away. Sara Webb reused *her* web password for SSH on the intranet, so the attacker pivots in as `swebb`. There, a SUID-root copy of the Python interpreter (`/opt/pitreport`) lets any user become root. Game over:

```
direct attacker -> intranet:22 : no route (segmented off from the edge)
WHOAMI swebb
SUID -rwsr-xr-x 1 root root 14472 /opt/pitreport
TROPHY APEX{customer_database_reached_by_chaining_weak_controls}
CUSTOMERS 8 records, total annual fee 324000
```

## The fixes, and the before/after

I fixed each link in the chain. The `hardened` build applies all of them (it is the same images with `MODE=hardened`):

| # | Weakness | Fix |
|---|---|---|
| 1 | SQL injection in the login and search | Parameterised queries (the user's text can never be SQL) |
| 2 | md5 password hashes | Slow PBKDF2 hashes (600,000 rounds), each with its own random salt |
| 3 | Admin's web password reused for SSH | A unique, strong SSH password |
| 4 | Engineer's web password reused on the intranet | A unique, strong SSH password |
| 5 | SUID-root interpreter on the intranet | Removed |

Running the *same* attack script against the hardened build ([`evidence/attack_hardened.txt`](evidence/attack_hardened.txt)):

```
[1] login bypass BLOCKED (query is parameterised)
    UNION dump BLOCKED (no hashes leaked)
[3] portal SSH BLOCKED (the old admin password does not work)
>>> OUTCOME: the chain was stopped before the customer database.
```

Because the foothold is gone, the attack can no longer *reach* the deeper controls. So I also ran a separate defender check that logs in with the new, legitimate credentials and confirms the lateral-movement and privilege-escalation holes really are closed ([`evidence/verify_hardened.txt`](evidence/verify_hardened.txt)):

```
REUSE old intranet password rejected (good)
SUID ls: cannot access '/opt/pitreport': No such file or directory
ESCALATION /opt/pitreport: not found
>>> deeper controls CLOSED
```

This is defence in depth on purpose: even if one fix had been missed, the next one still breaks the chain.

## How I built it

The lab is plain Docker Compose. Each host is a small Python program, so the whole thing builds from the repository with one command and needs no special tools.

- The **portal** runs a tiny web app (Flask) with the two injectable endpoints, plus an SSH service. A `MODE` environment variable switches every host between the `vuln` and `hardened` behaviour, so the two builds are the same code with the holes turned on or off.
- The **intranet** runs the SSH service, seeds the customer database as `root`-only, and (in `vuln` mode) drops the SUID interpreter in place.
- The SSH services use the `asyncssh` library rather than OpenSSH, only because the build environment cannot install system packages. They speak the real SSH protocol, and the weaknesses they carry — password authentication, password reuse, commands that drop to an unprivileged user who then finds a SUID escape — are exactly the ones a real server would have.
- The **attacker** box carries a hand-written TCP port scanner (so the lab needs no `nmap`), `requests` for the web exploit, and `paramiko` for SSH. The whole chain is one script, `exploit.py`, which runs unchanged against both builds and reports how far it got.

The libraries are pinned to current, patched versions. None of the lab's weaknesses come from an out-of-date dependency: they are all the deliberate, application-level mistakes above (the SQL injection, the weak hashing, the reused passwords and the SUID interpreter).

## Problems I ran into

### The build environment blocks the OS package mirrors

My first design used ordinary Debian images with OpenSSH and `sudo`, and the privilege escalation was a `sudo` misconfiguration. The cloud machine I build on can reach the Python package index but not the Debian mirrors, so `apt-get` failed on every image. I rebuilt all three hosts on `python:3.11-slim` with only pip-installable parts: `asyncssh` for the SSH services and a SUID-interpreter escalation in place of the `sudo` trick. The lesson stayed the same; the moving parts got simpler. The committed Dockerfiles install cleanly from PyPI on any normal machine.

### The UNION dump came back full of noise

The injected `UNION SELECT` shared the search query's `LIKE '%...%'`, so my first version returned every employee's real name *and* their hash, jumbled together, and the parser picked the wrong column for one row. Prefixing the payload with a string that matches no name (`zzz' UNION ...`) makes the legitimate half of the query return nothing, leaving a clean list of hashes.

### The segmentation check crashed instead of reporting

The step that proves the attacker cannot reach the intranet directly tried to open a socket to a host its network cannot even resolve, which raises a DNS error rather than a connection failure. I had to catch that case explicitly, otherwise the "this is working as intended" step looked like a bug.

### My fixed passwords had a predictable salt

The first hardened build used the username as the salt. That stops two people with the same password sharing a hash, but anyone who knows the usernames could prepare guesses in advance. Each password now has its own random salt, with the 600,000 rounds [OWASP recommends](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). I ran both builds again and got the same results.

## Limits

- The lab is a teaching model, not a copy of a real company. Real networks have many more hosts, real operating systems and defences such as logging, firewalls and intrusion detection that this lab does not model.
- The SSH services are a small Python stand-in for OpenSSH, chosen so the lab builds anywhere. They demonstrate the same weaknesses but are not a substitute for hardening a real OpenSSH server.
- The password-cracking step uses a tiny word list against deliberately weak passwords, to keep the demo fast. It shows *that* weak + md5 falls quickly, not how real cracking scales.

## Reproduce it

From `projects/28-attack-labs/company-network/lab/`:

```bash
./run.sh vuln        # build the company network, run the attack (it succeeds)
./run.sh hardened    # apply the fixes, run the same attack (it is stopped)
```

Each run builds the images, brings up the network on isolated internal networks, runs the attack from the attacker container, saves the log under `evidence/`, and tears everything down. You need Docker with the Compose plugin and, the first time, internet access to PyPI to build the images.
