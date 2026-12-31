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

## Catching the attack

Stopping a break-in is one half of the job. The other half is seeing it when it
happens, because no company gets every setting right forever. So I added logging
to the lab, wrote detection rules in the standard [Sigma](https://sigmahq.io/)
format, and then measured them honestly: how much of the attack they catch, and
how often they cry wolf on an ordinary day. The rules, the tooling and the
recorded days are in [`detection/`](detection).

### The logging

Every host now sends one JSON event per thing that happens — a web request, an
SSH login, a program starting, a guarded file being opened — to a **separate log
server**, the moment it happens. That separation matters: an attacker who takes
over a host can delete the logs stored on it, but not the copy that already left.
A **network watcher** sits beside each host, in its own container, and records
every connection attempt and whether it was refused. On a real server an access
log, `auditd` and a firewall log do this; here they are small Python programs,
because the lab's images carry no system packages. The field names are the usual
ones, so the rules are ordinary Sigma, not invented for this lab.

### The rules

Eleven rules raise an alert, each tagged with its [MITRE ATT&CK](https://attack.mitre.org/)
technique and an honest note of what might trip it by mistake. Three of them are
*counting* rules that fire only on a burst — four ports in a minute (a scan), or
five failed logins (password guessing) — rather than on any single event.

### What the rules caught

I played an ordinary eight-hour day, sped up 120 times, with four staff using
the portal, the admin working over SSH and an engineer on the internal server.
On five of those days the full attack ran somewhere in the middle. The score is
measured against the truth — every event from the attacker's address, and every
session opened from inside those sessions — never against the rules themselves.

On all five attack days the attack reached the customer database, and every step
that leaves a trace was caught:

| Attack step | Caught by | Days |
|---|---|---|
| Scan the portal's ports | `port_scan` | 5 / 5 |
| Get past the login | `sql_injection_login` | 5 / 5 |
| Read the password hashes | `sql_injection_search` | 5 / 5 |
| Crack them | — nothing to see; it happens on the attacker's own machine | — |
| Log in to the portal server | `admin_login_new_address` | 5 / 5 |
| Run commands on the portal | `encoded_python` | 5 / 5 |
| Move to the internal server | `portal_to_intranet_login` | 5 / 5 |
| Look around there | — looks exactly like the engineer's own work | — |
| Become root | `suid_inline_code` | 5 / 5 |
| **Open the customer database** | **`customer_database_read` (critical)** | **5 / 5** |

Two steps are invisible on purpose, and saying so is the honest part. Cracking
the hashes happens offline, on the attacker's laptop, so nothing in the company
could log it. And once the attacker is on the internal server, the commands they
run to look around (`whoami`, `ls /opt/apex`) are the same ones the engineer runs
all day, so no rule *should* fire on them. Neither gap matters, because the steps
on either side — the login, the lateral move, the escalation and the theft
itself — are all caught.

### What the rules got wrong

The harder, more revealing number is the false alarms: alerts raised on a day
when nothing bad happened. Over six quiet days (2,826 events) the rules raised
**18 false alarms, about three a day**, and four of them were high or critical:

| Rule | False alarms | Why it fired on a normal day |
|---|---|---|
| `encoded_python` | 6 | the admin's own automation sends its code base64-encoded, which looks just like the attacker hiding theirs |
| `admin_login_new_address` | 3 | the admin logged in from a hotel while away at a circuit |
| `suid_search` | 3 | the admin ran `find / -perm -4000` as a routine audit |
| `customer_database_read` | 2 | **an engineer used the privileged report tool as a quick calculator against the database** |
| `suid_inline_code` | 2 | the same calculator use |
| `password_guessing_web` | 2 | someone mistyped their password five times |

The two critical false alarms are the interesting ones, and they come from a
single habit: an engineer running `/opt/pitreport -c "...customers.db..."` to
count the customers without opening the report file. That is the *exact* action
the thief takes at the end of the chain — an ordinary user, running code as root,
reading the customer database. No rule can tell the two apart, because at the
level of what the computer does, they are the same thing.

### The lesson: hardening and detection help each other

That last point is the whole argument for the fixes. I played three more quiet
days on the **hardened** build, where the SUID report tool is gone. The high and
critical false alarms vanished completely — **zero** over 1,451 events, against
four on the vulnerable build — because the dangerous tool that caused them no
longer exists. Removing the over-privileged tool does two things at once: it
closes the privilege-escalation hole *and* it removes the behaviour that a
detection rule could never safely tell apart from an attack. Good hardening makes
detection easier, not harder.

And on the hardened build the attack is still *seen*, even though it is stopped:
the port scan and both SQL-injection attempts are flagged at the front door,
before the login that no longer works. Hardening stops the breach; detection
still records the attempt.

Every number here is rebuilt by [`detection/score.py`](detection/score.py), and
the test `tests/test_intrusion_detection.py` reruns the detection against the
committed days whenever a rule changes.

## How I built it

The lab is plain Docker Compose. Each host is a small Python program, so the whole thing builds from the repository with one command and needs no special tools.

- The **portal** runs a tiny web app (Flask) with the two injectable endpoints, plus an SSH service. A `MODE` environment variable switches every host between the `vuln` and `hardened` behaviour, so the two builds are the same code with the holes turned on or off.
- The **intranet** runs the SSH service, seeds the customer database as `root`-only, and (in `vuln` mode) drops the SUID interpreter in place.
- The SSH services use the `asyncssh` library rather than OpenSSH, only because the build environment cannot install system packages. They speak the real SSH protocol, and the weaknesses they carry — password authentication, password reuse, commands that drop to an unprivileged user who then finds a SUID escape — are exactly the ones a real server would have.
- The **attacker** box carries a hand-written TCP port scanner (so the lab needs no `nmap`), `requests` for the web exploit, and `paramiko` for SSH. The whole chain is one script, `exploit.py`, which runs unchanged against both builds and reports how far it got.

The libraries are pinned to current, patched versions. None of the lab's weaknesses come from an out-of-date dependency: they are all the deliberate, application-level mistakes above (the SQL injection, the weak hashing, the reused passwords and the SUID interpreter).

For the detection half, the logging is deliberately kept *outside* the thing it watches. The log server and the two network watchers are separate containers, and the program watcher runs as root, so a user who takes over a service cannot see or switch off the record of what they did. The network watcher reads only the first packets of each connection, never their contents. The staff "day" is one program playing four people at once, with the awkward moments built in on purpose — mistyped passwords, names with an apostrophe, the admin working from a hotel, automation that sends its code encoded — because those are exactly what makes a detection rule cry wolf, and a measurement that left them out would be flattering and useless.

## Problems I ran into

### The watcher accidentally disarmed the attack

The program watcher follows a command with `ptrace`. My first version had the child call `PTRACE_TRACEME` and the watcher attach as its parent. That quietly broke the lab: the kernel judges a set-user-ID program by the tracer's rights, and because the traced child had asked to be traced, the SUID interpreter silently dropped its root powers, so the privilege-escalation step failed — the attack looked stopped when really the watcher had defanged it. Switching to `PTRACE_SEIZE`, where the watcher attaches from its own side with full rights, let the SUID escape work exactly as it does unwatched. It was a sharp reminder that the act of observing a system can change what it does.

### The build environment blocks the OS package mirrors

My first design used ordinary Debian images with OpenSSH and `sudo`, and the privilege escalation was a `sudo` misconfiguration. The cloud machine I build on can reach the Python package index but not the Debian mirrors, so `apt-get` failed on every image. I rebuilt all three hosts on `python:3.11-slim` with only pip-installable parts: `asyncssh` for the SSH services and a SUID-interpreter escalation in place of the `sudo` trick. The lesson stayed the same; the moving parts got simpler. The committed Dockerfiles install cleanly from PyPI on any normal machine.

### The UNION dump came back full of noise

The injected `UNION SELECT` shared the search query's `LIKE '%...%'`, so my first version returned every employee's real name *and* their hash, jumbled together, and the parser picked the wrong column for one row. Prefixing the payload with a string that matches no name (`zzz' UNION ...`) makes the legitimate half of the query return nothing, leaving a clean list of hashes.

### The segmentation check crashed instead of reporting

The step that proves the attacker cannot reach the intranet directly tried to open a socket to a host its network cannot even resolve, which raises a DNS error rather than a connection failure. I had to catch that case explicitly, otherwise the "this is working as intended" step looked like a bug.

### My fixed passwords had a predictable salt

The first hardened build used the username as the salt. That stops two people with the same password sharing a hash, but anyone who knows the usernames could prepare guesses in advance. Each password now has its own random salt, with the 600,000 rounds [OWASP recommends](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). I ran both builds again and got the same results.

## Limits

- The lab is a teaching model, not a copy of a real company. Real networks have many more hosts and real operating systems; the logging and rules here stand in for an access log, `auditd` and a firewall log, but a real detection setup has far more of both.
- The SSH services are a small Python stand-in for OpenSSH, chosen so the lab builds anywhere. They demonstrate the same weaknesses but are not a substitute for hardening a real OpenSSH server.
- The password-cracking step uses a tiny word list against deliberately weak passwords, to keep the demo fast. It shows *that* weak + md5 falls quickly, not how real cracking scales.
- The false-alarm rate is measured against *my* guess at how often ordinary slips happen. The rules are tuned on three days and then frozen and measured on twelve they were never adjusted against, but the mix of normal behaviour is still invented, not drawn from a real company.

## Reproduce it

From `projects/28-attack-labs/company-network/lab/`:

```bash
./run.sh vuln          # build the company network, run the attack (it succeeds)
./run.sh hardened      # apply the fixes, run the same attack (it is stopped)
./run_watched.sh dev 1 exploit.py vuln   # record a full day with the attack and logging
```

Each `run.sh` pass builds the images, brings up the network on isolated internal networks, runs the attack from the attacker container, saves the log under `evidence/`, and tears everything down. `run_watched.sh` plays a whole working day with staff and logging and saves it under `_out/`; [`detection/score.py`](detection/score.py) then turns that into the numbers above. You need Docker with the Compose plugin and, the first time, internet access to PyPI to build the images.
