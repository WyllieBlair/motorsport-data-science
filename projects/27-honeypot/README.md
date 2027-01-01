# Honeypot

**Question:** can a decoy computer record what attackers do without becoming a way in?

**Answer:** in my own tests, yes. It held off all 11 kinds of attack I tried on it and was still answering visitors after each one. It never ran a command or contacted another machine. Records of 782,472 real visits to other people's honeypots then showed how attackers would have spotted my first version, so I fixed it. My own honeypot has not faced real attackers yet.

![The page where you play the attacker, with the honeypot's notes beside it](../../docs/assets/honeypot.png)

[Break into it yourself](../../docs/honeypot/index.html).

## Why leave bait out

Any computer on the internet gets strangers trying its door. A honeypot is a computer nobody has a reason to visit, so everyone who does is worth studying. Defenders learn which passwords, addresses and downloads to block.

It is also a risk. A badly built one gives an attacker a machine to use against others, so most of the work here went into making sure it can't.

## How it works

It opens two doors:

- A login over SSH, the usual way to control a server from far away. It refuses the first two passwords from an address and accepts the third, whatever it is. The visitor then gets a pretend shell.
- A web page with a login form that never works. It also records which pages scanners ask for.

The pretend shell remembers small files a visitor writes, only in memory and only until they leave. It answers common commands, such as `uname` and `cat /etc/passwd`, from text prepared in advance. A download always "fails", and the address goes in the log.

Each command is then matched to a goal: test the machine, look around, bring in a program, keep a way in, hide the traces or remove rivals.

## Turning it against someone else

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

## What real attackers do

I ran the same analysis on eight days of the public [CyberLab record](https://doi.org/10.5281/zenodo.3687527), from June 2019 to February 2020. It covers 59 honeypots at universities and companies, and 782,472 SSH visits from 12,589 addresses.

![How far real visitors got](../../docs/assets/honeypot-attacks.png "The first graph counts every visit. The second counts each address once, however often it came back.")

Each address counts once, by the furthest it got.

Most attackers only guess passwords. The password tried from most addresses was `123456`, by 4,351 of them. A few busy addresses use the machine as a stepping stone: 209 gave no commands and only asked it to pass traffic on, often to email servers, which is how spam is sent through somebody else's computer.

Most of those who gave commands ran the same program. 4,016 of 4,258 addresses wrote a file with the same odd name. That program tests the machine first, by writing a small file and reading it back. It also changes the password, so the owner is locked out.

| What they were after | Addresses, of the 4,258 that gave commands |
|---|---|
| Look around | 4,229 |
| Keep a way in | 4,071 |
| Test the machine | 4,017 |
| Bring in a program | 611 |
| Hide the traces | 51 |
| Remove rivals | 2 |

### Whether they would have spotted my decoy

My first version forgot every file a visitor wrote. In 3,478 visits the program left a marker file and then read it back. I replayed those commands: the first version failed that check every time, and the new one passes it every time.

### Reading their goals

I wrote the rules on the first three days. Then I took the kinds of command that first appeared on later days and had an AI assistant, Claude, label each one before the rules' answers were seen.

| Test | New kinds of command | Goals exactly right |
|---|---|---|
| October to December, with the first rules | 88 | 56 (64%) |
| January and February, after correcting them | 27 | 18 (67%) |

So about a third of new tricks are misread. New kinds are rare, though: most commands are the same few, repeated.

## Protecting people in the log

- Addresses are replaced with codes. The same address always gets the same code, but it can't be turned back without a secret key.
- A report only shows a password if at least five addresses tried it. A rarer one could be somebody's real password.

## How I built it

I began with what it must never do: run, open, save or fetch anything a visitor sends. That ruled out handing out a real shell and trying to contain it. Encryption is easy to get wrong, so [AsyncSSH](https://asyncssh.readthedocs.io) handles SSH. The shell, the web page, the limits and the log are my own code. Visitors, time, commands, message sizes and the log all have a limit, because an attacker will try to use up whatever doesn't.

The attacks run against the finished program, not its parts. I also removed protections from a copy and ran the same attacks, to check that they would notice.

The page has its own version of the shell. A test types 3,000 random lines into both and expects the same answers.

## Problems I ran into

### My attacks missed a broken honeypot

All 11 attacks were held off on the first run, which made me suspicious. I made a weakened copy that ran some commands, passed traffic on and had no log limit. The attack that fills the disk still counted as held off, although the log had grown past twice its limit. My test only asked whether the honeypot still answered, and it did.

The tests now also check the log's size, that every entry is readable, that no entry comes from an invented visitor, how many connections one address holds, and memory. The weakened copy then failed, and the real one still passed.

### Random noise got a polite answer

Sending raw bytes to the web door returned "Not found" where a real server says "Bad request". A scanner could use that to spot the decoy. It now gives the usual answer.

### Real attackers would have seen through it

I had listed "it forgets files" as a small limit, thinking only a careful person would notice. The real record showed that the most common attack program checks exactly that. The shell now remembers a few small files, and answers the other commands that program uses, such as `ls -lh $(which ls)`. It holds at most 20 made files or folders, so the memory can't be used up.

### One missing space hid a password change

My rules found nobody trying to keep a way in on the first real day. That looked wrong. The commands were there, written as `|chpasswd|bash`, and my rule expected a space after the name.

### The rules barely improved on new tricks

Correcting the rules after the first test got them to 87 of the same 88 kinds. On kinds they had never seen, they were right 67% of the time, against 64% before. Fixing yesterday's misses did little for tomorrow's, so I kept the second result as it is and did not tune again.

### Searching for a tool looked like using it

`ls /tmp | grep wget` only looks for a file, but my first rules called it an attempt to bring in a program, because the word `wget` was there. A tool now counts only where a command can start.

## Limits

- No real attacker has reached it yet. I wrote both the attacks and the defences, so there may be holes I didn't think of.
- The attacks came from one computer. A crowd from many addresses could fill all 200 places and keep others out.
- The real attacks are eight days from 2019 and 2020, on honeypots with different settings from mine. Today's attackers may behave differently.
- An AI assistant labelled the commands and helped write the rules, and no person checked the labels. So the scores show agreement with its reading, not proven accuracy.
- Replaying commands shows what my decoy would answer, not what the attacker would do next.
- A careful person would still spot the decoy. Its clock never moves, for example.
- It stores where a program would have come from, but never the program, so it can't say what it does.

## Next steps

Put the honeypot on a rented server for a few weeks. The [setup steps](deploy/README.md) cover how to do that safely.

## Sources

- Sedlar and others, [CyberLab honeynet dataset](https://doi.org/10.5281/zenodo.3687527) (2020).
- [AsyncSSH](https://asyncssh.readthedocs.io): the SSH library.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
pip install -e "../..[honeypot]"
python run.py        # attack it, about 45 seconds
python honeypot.py   # run it, for this computer only
python attacks.py    # report on its log
python real.py       # the public record, about 300 MB
```

With it running, `ssh -p 2222 root@127.0.0.1` in another window lets you be the visitor. The decoy is in [`honeypot.py`](honeypot.py) and [`decoy_shell.py`](decoy_shell.py), the attacks in [`run.py`](run.py), my labels in [`labels.csv`](labels.csv) and the goal rules in [`goals.json`](../../docs/honeypot/goals.json).

The real attacks are from Sedlar, Kren, Štefanič Južnič and Volk, [CyberLab honeynet dataset](https://doi.org/10.5281/zenodo.3687527) (2020), under CC BY 4.0. I converted eight daily files and counted what is in them. Addresses were already replaced with codes.
