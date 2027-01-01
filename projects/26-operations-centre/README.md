# Security operations centre

Your queue is full of alerts. Most mean nothing. One of them may be the start of a break-in.

**In short:** The page puts you at the desk of a made-up company with about 40 false alarms a day and, usually, one attacker. In 500 simulated break-ins on busy days, an analyst working through alerts in the ranking model's order never let the attacker take data. With the most serious rules first, data was taken in 60 of the 500. With the oldest first, it was 194.

![The operations centre partway through a shift, with an alert open about one infected computer](../../docs/assets/operations-centre.png)

[Start a shift](../../docs/operations-centre/index.html).

Everything about the company is simulated: its staff, machines, logs, false alarms and attackers. The detection rules, the ranking model and the search are real code that works on those logs. None of it has been tried on a real company's alerts. The ranking has been tried on [real detection tools watching staged attacks](#alerts-from-real-tools).

## The analyst's job

Companies watch their computers from a security operations centre. Most of the alerts there mean nothing, and an analyst has minutes for each one. The skill is in choosing what to read first, telling a real attack from an ordinary Tuesday, and switching off enough to stop an attacker without stopping the company. This project covers all three, and then shows you what you missed.

## What you can do

1. Sort the alerts. Each has its log entries, what is known about the person and the machine, past alerts of the same kind, and any IT ticket. You can also call the person.
2. Trace the break-in. Search every log entry so far by person, machine or address, and see who else the attacker reached.
3. Respond. Take machines offline, lock accounts and block addresses. Your clock runs the whole time, and so does the attacker's.
4. Read the debrief. It shows what the attacker did, what you prevented, which alerts you misjudged and how much work you cost people who weren't involved.

About one shift in six has no break-in at all, because in the real job you don't know that there is one.

## Results

A stand-in analyst worked 500 new shifts, 100 for each kind of break-in. It judges every alert it opens correctly and always responds the same way, so the only difference is which alert it opens first.

![Share of shifts in which the attacker took data, for each order of working](../../docs/assets/operations-centre-orders.png "Shorter is better. It means the attacker took data in fewer shifts.")

| Shift | Order | Time to detect, median | Time to detect, mean | Data taken |
|---|---|---|---|---|
| Usual day | Oldest first | 12 min | 22 min | 29 of 500 |
| | Most serious rule first | 9 min | 19 min | 3 of 500 |
| | Ranking model | 8 min | 17 min | 0 of 500 |
| Busy day | Oldest first | 46 min | 55 min | 194 of 500 |
| | Most serious rule first | 22 min | 31 min | 60 of 500 |
| | Ranking model | 11 min | 20 min | 0 of 500 |

Time to detect runs from the attacker's first step to the first real alert being read. Security teams usually report the mean, called MTTD. It is higher here because a few slow cases pull it up, so the median says more about a typical shift. A busy day has twice as many false alarms.

On a usual day the ranking hardly matters. One analyst can read nearly everything, so simply putting serious rules first does about as well. On a busy day it matters a lot, because alerts pile up faster than anyone can read them.

Most of the difference is the stolen mailbox. With serious rules first, it cost data in 46 of 100 busy shifts. No malware is involved, so the rules that catch it all look minor.

Zero in 500 doesn't mean never. With that many shifts, the true rate could still be about 0.6%.

## A break-in it has never seen

This is the question that matters, because real attackers don't repeat the training data. I trained the model again five times, each time leaving out one kind of break-in, then tested it on that kind.

![Average precision on each kind of break-in when it was left out of training, before and after fixing the directions](../../docs/assets/operations-centre-unseen.png "Further right is better. The line between two marks is how much the fix changed.")

Average precision scores the order of a list, where 1 puts every real alert at the top. Sorting by severity alone averages 0.22. The final model averages 0.94 on the four kinds it learned from, and 0.83 on kinds left out. In the stand-in's 500 busy shifts, always using a model that had never seen that kind of break-in, data was taken once.

The model on the page has never learned from the poisoned update, so that shift is a fair test of it every time you get one.

## Alerts from real tools

The model partly works on real tools' alerts, and a one-line rule does better. I tested the model from this page, with nothing changed, on the [AIT Alert Data Set](https://zenodo.org/records/8263181): 2.66 million alerts from Wazuh, Suricata and AMiner, three detection tools that companies use. They watched eight small test networks for four to six days each. The tools are real. The networks were built for research, and scripts played both the staff and the attacker.

![Average precision on the day of the break-in at each of the eight networks, for three orders of working](../../docs/assets/operations-centre-real.png "Further right is better. Each row is one network, with three ways of choosing what to read first.")

| Order on the day of the break-in | Average precision | Time to find it | Found before the attacker had control |
|---|---|---|---|
| Most serious first | 0.07 | 46 min | 6 of 8 |
| This page's model, unchanged | 0.68 | 19 min | 8 of 8 |
| The same model, relearned on the other seven networks | 0.74 | 19 min | 8 of 8 |
| Rarest rule first | 0.77 | 19 min | 8 of 8 |

Average precision is the mean of the eight networks and time is the median, for an analyst reading one alert every 8 minutes. "Rarest rule first" has no model: it counts how often each rule fired on earlier days and puts the quietest rules at the top.

The model carried over from the simulation, and beat severity order at all eight networks. A random order would score 0.07, so severity was no help at all. The simple rule was ahead at all eight, though only just at two. Take away the model's one fact about how often a rule fires, and it falls from 0.68 to 0.12. That fact does the work, and the simple rule uses it better.

One lesson from the simulation was wrong here. The model treats an address that sets off several rules as a strong sign of an attack. In these networks, ordinary websites did that all day. Without that fact it scores 0.73.

Nothing found the slow theft. The attacker was also sneaking files out from the start of each recording. On the second day, at the seven networks where the tools noticed it, no order averaged above 0.16. It was already there when the counting began, so it looked normal.

Rarity may be flattering here. Each network was attacked once and scripted staff repeat themselves, so anything unusual was likely to be the attack. Real companies have odd days, and are scanned by strangers all the time.

## Inside the company

1. The company. 90 people and 98 machines produce about 2,200 log entries a shift. Around 20 kinds of harmless event look like attacks: a workbook that runs a script, a salesperson logging in from Singapore, the weekly security scan.
2. The attackers. There are five: a fake invoice that ends in ransomware, a stolen mailbox that ends in a false payment, a hole in the online shop, a leaver taking the customer list, and a trusted program with a poisoned update. Each works in steps and needs working access for every one. If you block an address, malware tries its second one after 25 minutes. If you lock one stolen account, the attacker looks for another.
3. The rules. 21 detection rules read the logs and raise alerts. They know nothing about the attacker, so the false alarms come out of ordinary work rather than being labelled as false. Each rule names the matching method in [MITRE ATT&CK](https://attack.mitre.org), a public list of what real attackers do.
4. The ranking. A logistic regression scores each alert from 15 facts, such as whether it has happened there before, whether a ticket explains it, and what else has happened to the same person, machine or address. The page shows which facts moved the score.
5. The clock. The whole shift is worked out again from its number and your actions after each click. A test checks that an action never changes anything before it.

## Making it playable

An analyst sorts, investigates, responds and reports, so the page has those four parts. It would have been easier to make up a list of alerts. Making logs and running real rules on them means you can search for evidence the alert didn't show you. Nearly every rule that catches an attacker also fires on ordinary work, so no rule gives the answer away.

The ranking model learned from 1,500 simulated shifts, and I compared versions on 600 more. The 500 test shifts were made separately, and played no part in those choices.

The tests check that the attackers do full damage when nobody acts, that they are stopped when everything they use is switched off, and that the ranking gives the same answer when the hidden labels are deleted.

## What I got wrong

### It had learned my attackers, not attacks

The first ranking model scored above 0.9 on four of the five break-ins. When I left the stolen mailbox out of training, it fell to 0.09, worse than sorting by severity. It could see which rule had fired, so it had memorised which rules my attackers set off. Rules that only the mailbox attack used had never been anything but false alarms, so it pushed them to the bottom.

I took the rule names out and gave it facts that apply to any alert. That wasn't enough. It still learned that logins from abroad are a good sign, because in the other four break-ins they always were. So I fixed the direction of every fact: a login from abroad may raise a score or do nothing, but never lower it. The unseen mailbox went from 0.10 to 0.82, at a small cost on the kinds it already knew.

### People were in two places at once

Travelling staff logged in from Singapore while also working at their desks in Australia. That made "this person is in two places" useless as a clue, though it is one of the best clues in real life. Travellers are now chosen before the day starts, and their own computers stay quiet.

### You could lose without a fair chance

In the fake invoice shift, the attacker steals an IT account from the first computer's memory. In the first full run-through I cut off everything I knew about and was still told that the attacker had a way in, through an account no alert had mentioned. IT staff now log in to that computer earlier in the day, and the alert lists every login at risk.

### The answer key for the real alerts was only a timetable

The published labels say when each attack step ran, not which alerts it caused. Of the alerts inside those times, 17,483 had nothing to do with the attack, such as staff checking their email. The file theft ran for days, but its labelled hour starts when it stops, so 144,584 of its 146,013 alerts counted as harmless.

I marked each alert by what it names instead: the attacker's address, the server they broke into, or the disguised lookups that carried the files. My first version marked some scans as harmless, because the attacker shared an address with staff working from home. I only noticed after seeing scores. Fixing it raised the model from 0.62 to 0.68 and the simple rule from 0.68 to 0.77. Scored against the published times alone, the order of the three is the same: 0.17, 0.45 and 0.48.

## Limits

- It is my simulation. I wrote the attackers, the false alarms and the model that separates them. Real attacks and real companies are messier, so the figures compare ways of working here and nothing more.
- The stand-in never misjudges an alert. A person does, so real shifts go worse than the table.
- The poisoned update wasn't fully hidden from me. The model never learned from it, but I saw its score while choosing between versions.
- Low scores are slightly too low. Of the alerts given less than a 10% chance, 2.6% were real, against the 1% predicted.
- Attackers follow a script. They try another route when blocked, but they don't notice you or change their goal.
- Switching things off always works at once, and everyone but the leaver tells the truth on the phone.
- The real alerts are missing some facts. They have no IT tickets, job roles or travel, so 6 of the model's 15 facts were always zero. A seventh, whether it is a server, was the same for every alert.
- AMiner gives no severity, so I gave its alerts the level of an ordinary error. Putting them all at the top instead lifts severity order to 0.22, still far behind.
- Eight networks, one attacker. The same script attacked all of them with small changes, so this is closer to one test repeated than to eight separate ones.

## Next steps

- Test on a real company's alerts, where rare things are not always attacks. Microsoft's [GUIDE dataset](https://arxiv.org/abs/2407.09017) has a million labelled incidents from real companies.
- Rebuild the ranking around the simple rule, and keep an extra fact only if it beats that rule on networks it has not seen.
- Let the ranking learn from the alerts you close during a shift.
- Add an attacker that notices when it is being blocked, and changes its plan.

## Sources

- [MITRE ATT&CK](https://attack.mitre.org): the attack methods each rule is matched to.
- Splunk, [security operations metrics](https://www.splunk.com/en_us/blog/learn/security-operations-metrics.html): mean time to detect (MTTD).
- Microsoft, [AI-Driven Guided Response for Security Operation Centers](https://arxiv.org/abs/2407.09017) (2024): the same ranking problem on real alerts.
- Landauer, Skopik and Wurzenberger, [Introducing a New Alert Data Set for Multi-Step Attack Analysis](https://doi.org/10.1145/3675741.3675748) (2024): the [AIT Alert Data Set](https://zenodo.org/records/8263181), the alerts from real tools, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They are downloaded, not copied here.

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

It takes about a minute and downloads nothing. The test on real tools is separate. It downloads 96 MB, then takes about a minute (run it before `chart.py`):

```bash
python real.py
```

The page and the tests share the files in [`docs/operations-centre/`](../../docs/operations-centre/engine.js). Every test shift is in [`results/shifts.csv`](results/shifts.csv), and the scores for each network are in [`results/real-alerts.csv`](results/real-alerts.csv).
