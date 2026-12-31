# Security operations centre

**Question:** could you spot a break-in among the false alarms, and stop it in time?

**Answer:** take a shift and find out. The page puts you at the desk of a made-up company with about 40 false alarms a day and, usually, one attacker. In 500 simulated break-ins on busy days, an analyst working through alerts in the ranking model's order never let the attacker take data. With the most serious rules first, data was taken in 60 of the 500. With the oldest first, it was 194.

![The operations centre partway through a shift, with an alert open about one infected computer](../../docs/assets/operations-centre.png)

[Start a shift](../../docs/operations-centre/index.html).

**Everything about the company is simulated:** its staff, machines, logs, false alarms and attackers. The detection rules, the ranking model and the search are real code that works on those logs. None of it has been tried on a real company's alerts.

## Why it matters

Companies watch their computers from a security operations centre. Most of the alerts there mean nothing, and an analyst has minutes for each one. The skill is in choosing what to read first, telling a real attack from an ordinary Tuesday, and switching off enough to stop an attacker without stopping the company. This project covers all three, and then shows you what you missed.

## What you can do

1. **Sort the alerts.** Each has its log entries, what is known about the person and the machine, past alerts of the same kind, and any IT ticket. You can also call the person.
2. **Trace the break-in.** Search every log entry so far by person, machine or address, and see who else the attacker reached.
3. **Respond.** Take machines offline, lock accounts and block addresses. Your clock runs the whole time, and so does the attacker's.
4. **Read the debrief.** It shows what the attacker did, what you prevented, which alerts you misjudged and how much work you cost people who weren't involved.

About one shift in six has no break-in at all, because in the real job you don't know that there is one.

## Results

A stand-in analyst worked 500 new shifts, 100 for each kind of break-in. It judges every alert it opens correctly and always responds the same way, so the only difference is which alert it opens first.

![Share of shifts in which the attacker took data, for each order of working](../../docs/assets/operations-centre-orders.png)

| | Order | Time to find it | Data taken |
|---|---|---|---|
| Usual day | Oldest first | 12 min | 29 of 500 |
| | Most serious rule first | 9 min | 3 of 500 |
| | Ranking model | 8 min | 0 of 500 |
| Busy day | Oldest first | 46 min | 194 of 500 |
| | Most serious rule first | 22 min | 60 of 500 |
| | Ranking model | 11 min | 0 of 500 |

Time to find it is the median, from the attacker's first step to the first real alert being read. A busy day has twice as many false alarms.

- **On a usual day the ranking hardly matters.** One analyst can read nearly everything, so simply putting serious rules first does about as well.
- **On a busy day it matters a lot,** because alerts pile up faster than anyone can read them.
- **Most of the difference is the stolen mailbox.** With serious rules first, it cost data in 46 of 100 busy shifts. No malware is involved, so the rules that catch it all look minor.
- **Zero in 500 doesn't mean never.** With that many shifts, the true rate could still be about 0.6%.

### Does it work on a break-in it has never seen?

This is the question that matters, because real attackers don't repeat the training data. I trained the model again five times, each time leaving out one kind of break-in, then tested it on that kind.

![Average precision on each kind of break-in when it was left out of training, before and after fixing the directions](../../docs/assets/operations-centre-unseen.png)

Average precision scores the order of a list, where 1 puts every real alert at the top. Sorting by severity alone averages 0.22. The final model averages 0.94 on the four kinds it learned from, and 0.83 on kinds left out. In the stand-in's 500 busy shifts, always using a model that had never seen that kind of break-in, data was taken once.

**The model on the page has never learned from the poisoned update,** so that shift is a fair test of it every time you get one.

## How it works

1. **The company.** 90 people and 98 machines produce about 2,200 log entries a shift. Around 20 kinds of harmless event look like attacks: a workbook that runs a script, a salesperson logging in from Singapore, the weekly security scan.
2. **The attackers.** There are five: a fake invoice that ends in ransomware, a stolen mailbox that ends in a false payment, a hole in the online shop, a leaver taking the customer list, and a trusted program with a poisoned update. Each works in steps and needs working access for every one. If you block an address, malware tries its second one after 25 minutes. If you lock one stolen account, the attacker looks for another.
3. **The rules.** 21 detection rules read the logs and raise alerts. They know nothing about the attacker, so the false alarms come out of ordinary work rather than being labelled as false. Each rule names the matching method in [MITRE ATT&CK](https://attack.mitre.org), a public list of what real attackers do.
4. **The ranking.** A logistic regression scores each alert from 15 facts, such as whether it has happened there before, whether a ticket explains it, and what else has happened to the same person, machine or address. The page shows which facts moved the score.
5. **The clock.** The whole shift is worked out again from its number and your actions after each click. A test checks that an action never changes anything before it.

## How I built it

1. **Start from the job.** An analyst sorts, investigates, responds and reports, so the page has those four parts.
2. **Write logs, not alerts.** It would have been easier to make up a list of alerts. Making logs and running real rules on them means you can search for evidence the alert didn't show you.
3. **Give every attack a harmless twin.** Nearly every rule that catches an attacker also fires on ordinary work, so no rule gives the answer away.
4. **Learn the ranking from other shifts.** The model learned from 1,500 simulated shifts, and I compared versions on 600 more. The 500 test shifts were made separately, and played no part in those choices.
5. **Test the promises.** Checks cover the attackers doing full damage when nobody acts, being stopped when everything they use is switched off, and the ranking giving the same answer when the hidden labels are deleted.

## Problems I ran into

### It had learned my attackers, not attacks

The first ranking model scored above 0.9 on four of the five break-ins. When I left the stolen mailbox out of training, it fell to 0.09, worse than sorting by severity. It could see which rule had fired, so it had memorised which rules my attackers set off. Rules that only the mailbox attack used had never been anything but false alarms, so it pushed them to the bottom.

I took the rule names out and gave it facts that apply to any alert. That wasn't enough. It still learned that logins from abroad are a good sign, because in the other four break-ins they always were. So I fixed the direction of every fact: a login from abroad may raise a score or do nothing, but never lower it. The unseen mailbox went from 0.10 to 0.82, at a small cost on the kinds it already knew.

### People were in two places at once

Travelling staff logged in from Singapore while also working at their desks in Australia. That made "this person is in two places" useless as a clue, though it is one of the best clues in real life. Travellers are now chosen before the day starts, and their own computers stay quiet.

### You could lose without a fair chance

In the fake invoice shift, the attacker steals an IT account from the first computer's memory. In the first full run-through I cut off everything I knew about and was still told that the attacker had a way in, through an account no alert had mentioned. IT staff now log in to that computer earlier in the day, and the alert lists every login at risk.

## Limits

- **It is my simulation.** I wrote the attackers, the false alarms and the model that separates them. Real attacks and real companies are messier, so the figures compare ways of working here and nothing more.
- **The stand-in never misjudges an alert.** A person does, so real shifts go worse than the table.
- **The poisoned update wasn't fully hidden from me.** The model never learned from it, but I saw its score while choosing between versions.
- **Low scores are slightly too low.** Of the alerts given less than a 10% chance, 2.6% were real, against the 1% predicted.
- **Attackers follow a script.** They try another route when blocked, but they don't notice you or change their goal.
- **Switching things off always works at once,** and phone answers are always honest except from the leaver.

## Next steps

- Test the same kind of ranking on real alerts. Microsoft's [GUIDE dataset](https://arxiv.org/abs/2407.09017) has a million labelled incidents from real companies, and the AIT alert dataset has real detection tools watching staged attacks.
- Let the ranking learn from the alerts you close during a shift.
- Add an attacker that notices when it is being blocked, and changes its plan.

## Sources

- [MITRE ATT&CK](https://attack.mitre.org): the attack methods each rule is matched to.
- Microsoft, [AI-Driven Guided Response for Security Operation Centers](https://arxiv.org/abs/2407.09017) (2024): the same ranking problem on real alerts.

## Reproduce it

Install the repo as described in the [main README](../../README.md). You also need [Node](https://nodejs.org) 22 or later. From this folder:

```bash
mkdir -p ../../data/operations-centre
node run.mjs shifts > ../../data/operations-centre/alerts.csv
python train.py
node run.mjs test > results/shifts.csv
python chart.py
node --test engine.test.mjs
```

It takes about a minute and downloads nothing. The page and the tests share the files in [`docs/operations-centre/`](../../docs/operations-centre/engine.js). Every test shift is in [`results/shifts.csv`](results/shifts.csv).
