# Honeypot

**Question:** can a decoy computer record what attackers do without becoming a way in?

**Answer:** in my own tests, yes. It held off all 11 kinds of attack I tried on it and was still answering visitors after each one. It never ran a command or contacted another machine. It has not faced real attackers yet.

![The page where you play the attacker, with the honeypot's notes beside it](../../docs/assets/honeypot.png)

[Break into it yourself](../../docs/honeypot/index.html).

## Why it matters

Any computer on the internet gets strangers trying its door. A honeypot is a computer nobody has a reason to visit, so everyone who does is worth studying. Defenders learn which passwords, addresses and downloads to block.

It is also a risk. A badly built one gives an attacker a machine to use against others, so most of the work here went into making sure it can't.

## How it works

It opens two doors:

- **A login over SSH**, the usual way to control a server from far away. It refuses the first two passwords from an address and accepts the third, whatever it is. The visitor then gets a pretend shell.
- **A web page with a login form** that never works. It also records which pages scanners ask for.

The pretend shell answers common commands, such as `uname` and `cat /etc/passwd`, from text prepared in advance. A download always "fails", and the address goes in the log.

Each command is then matched to a goal: look around, bring in a program, keep a way in, hide the traces or remove rivals.

## Results

I attacked it from the same computer. A watcher inside its process reported anything it did to the machine. An attack counts as held off only if the honeypot started no program, opened no outside connection, wrote no file except its log, kept that log correct and within its limit, and still answered a new visitor.

| Attack | Held off | What stopped it |
|---|---|---|
| Run a program on it | Yes | Commands are only ever compared with a list |
| Read its real files | Yes | Its files are text inside the program |
| Attack other machines through it | Yes | Every request to pass traffic on is refused and logged |
| Upload a file | Yes | File transfer is off |
| Fake a log entry | Yes | Line breaks and control characters are escaped |
| Send 200 bursts of random bytes | Yes | Broken messages end the visit |
| Send huge commands and requests | Yes | Each entry keeps 2,000 characters. Memory stayed near 50 MB |
| Open 1,000 connections at once | Yes | 10 at a time from one address, 200 in total |
| Keep a request open by sending it slowly | Yes | Web visits end after 15 seconds |
| Stay logged in for ever | Yes | SSH visits have a time limit (3 minutes, 20 seconds in this test) |
| Fill its disk with log entries | Yes | The log has a daily limit (50 MB, 3 MB in this test) |

## Protecting people in the log

- Addresses are replaced with codes. The same address always gets the same code, but it can't be turned back without a secret key.
- A report only shows a password if at least five addresses tried it. A rarer one could be somebody's real password.

## How I built it

1. **Decide what it must never do.** It must not run, open, save or fetch anything a visitor sends. That ruled out handing out a real shell and trying to contain it.
2. **Use a proven library for SSH.** Encryption is easy to get wrong, so [AsyncSSH](https://asyncssh.readthedocs.io) handles it. The shell, the web page, the limits and the log are my own code.
3. **Give everything a limit.** Visitors, time, commands, message sizes and the log all have one, because an attacker will try to use up whatever doesn't.
4. **Attack it.** The attacks run against the finished program, not its parts.
5. **Weaken it on purpose.** I removed protections from a copy and ran the same attacks, to check that they would notice.
6. **Copy the shell into the browser.** The page has its own version. A test types 3,000 random lines into both and expects the same answers.

## Problems I ran into

### My attacks missed a broken honeypot

All 11 attacks were held off on the first run, which made me suspicious. I made a weakened copy that ran some commands, passed traffic on and had no log limit. The attack that fills the disk still counted as held off, although the log had grown past twice its limit. My test only asked whether the honeypot still answered, and it did.

The tests now also check the log's size, that every entry is readable, that no entry comes from an invented visitor, how many connections one address holds, and memory. The weakened copy then failed, and the real one still passed.

### Random noise got a polite answer

Sending raw bytes to the web door returned "Not found" where a real server says "Bad request". A scanner could use that to spot the decoy. It now gives the usual answer.

### Searching for a tool looked like using it

`ls /tmp | grep wget` only looks for a file, but my first rules called it an attempt to bring in a program, because the word `wget` was there. A tool now counts only where a command can start.

## Limits

- **No real attackers yet.** I wrote both the attacks and the defences, so there may be holes I didn't think of.
- The attacks came from one computer. A crowd from many addresses could fill all 200 places and keep others out.
- The goal rules were checked on 15 commands I wrote. Real attackers will use ones they miss.
- A careful person would spot the decoy. It forgets files they create, and its clock never moves. It is built for automated attacks.
- It stores where a program would have come from, but never the program, so it can't say what it does.

## Next steps

Run the same analysis on a public record of real attacks. After that, put the honeypot on a rented server for a few weeks. The [setup steps](deploy/README.md) cover how to do that safely.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
pip install -e "../..[honeypot]"
python run.py        # attack it, about 45 seconds
python honeypot.py   # run it, for this computer only
python attacks.py    # report on its log
```

With it running, `ssh -p 2222 root@127.0.0.1` in another window lets you be the visitor. The decoy is in [`honeypot.py`](honeypot.py) and [`decoy_shell.py`](decoy_shell.py), the attacks in [`run.py`](run.py) and the goal rules in [`goals.json`](../../docs/honeypot/goals.json).
