# Sensor anomaly detection

A speed sensor starts to read 5% low. Simple limits almost never notice.

**In short:** A car's speed sensor can be checked against its engine. Added to simple limits, that typically caught a stuck sensor in 3 seconds, a 5% error in 18 and a slow drift in 31, in a season it had never seen. Simple limits alone missed almost all of the last two. The cost was one false alarm per car in about every five races, twice the target.

![Share of faults caught within a minute](../../docs/assets/sensor-anomaly.png "Longer bars are better. A missing bar is a fault that the method never noticed.")

[Break a sensor yourself](../../docs/sensor-check/index.html).

## The cost of a bad reading

A failing sensor can end a race or hide a real fault. Too many false alarms are just as harmful, because engineers stop listening.

## Results

The engine check compares road speed with engine speed and gear. Simple limits look at the speed sensor alone.

The telemetry is real. The faults are added by code, so the right answer is known. Five faults of each kind were added to each of 46 car races from six 2025 rounds (Sakhir, Suzuka, Miami, Spielberg, Monza and Singapore), giving 230 of each. Every choice was made on 2024 races before the 2025 ones were used.

Typical (median) seconds until the alarm:

| Fault | Simple limits | Engine check | Both together |
|---|---|---|---|
| Stuck at one value | 3.2 | 5.2 | 3.3 |
| Drops out to zero | 0.2 | 1.4 | 0.2 |
| Reads 5% low | Almost never caught | 17.2 | 17.8 |
| Drifts by 0.5 km/h each second | Almost never caught | 30.3 | 30.9 |
| One sample in ten spikes by 20 to 60 km/h | 31.2 | Mostly missed | 45.9 |

For spikes, both together caught 83% within two minutes, against 93% for simple limits alone.

## Separate alarm levels

Slow laps and racing laps get their own alarm levels, which made the checks quicker. With both checks together, against one set of levels from the same 2024 races:

| Measure | One set of levels | Separate levels |
|---|---|---|
| Stuck sensor, typical seconds | 5.5 | 3.3 |
| Spikes caught within two minutes | 33% | 83% |
| 5% error, typical seconds | 17.7 | 17.8 |
| False alarms in 46 car races | 7 | 9 |

They did not reduce false alarms: 7 against 9 is too close to call, and trials on the 2024 races gave a mixed answer too. The gain is that the limits at racing speed can be much tighter.

## Cutting the false alarms

The target is about 5 false alarms in the 46 test car races:

| Method | Levels from 8 rounds | Levels from 12 rounds | Separate levels, 12 rounds |
|---|---|---|---|
| Simple limits | 17 | 10 | 7 |
| Engine check | 12 | 9 | 7 |
| Both together | 18 | 7 | 9 |

Setting the levels on more races helped most, because a rare false alarm is only learned from if it happens in the races used.

Not every false alarm is a mistake. On lap 64 in Austria in 2024 the alarm went off for both Max Verstappen and Lando Norris, on the lap they collided.

## Which sensor has failed?

The check above knows that two sensors disagree, but not which one is wrong. That needs a third opinion, so I added one: how far the car's position moves.

![Share of faults put down to the right sensor within a minute](../../docs/assets/which-sensor.png "Longer bars are better. They count the times the right sensor was blamed.")

On ten 2025 races the project had never used, the new method named a sensor in 2,673 of 3,192 added faults, and 99% of those names were right. It covers the speed sensor, the engine speed and the position. It is not better at everything: small errors and random spikes are still hard, and at its planned setting it raised more false alarms than the earlier check.

### How it works

1. Three opinions. Speed comes from the speed sensor, from the engine and gear, and from the distance between positions.
2. A Kalman filter tracks the car's likely speed. It weighs each reading by how noisy that sensor usually is.
3. Ten filters run side by side. One assumes every sensor is healthy. Each of the others assumes that one sensor is failing in one way: off by an amount that changes slowly, wrong now and then, or giving nothing but nonsense.
4. The best explanation wins. Evidence adds up for whichever assumption predicts the readings best. The alarm goes off when it is strong enough, and a sensor is named once it is well ahead of the other two.
5. The speed is not lost. The winning filter corrects for the bad sensor or ignores it, so its own speed can stand in.

Each car's gear ratios, the delay between its two data feeds and the roughness of its data are learned from the opening laps. The filters also allow for tyres changing size as they wear.

### How it was tested

I wrote the plan down and committed it before looking at the test races: every unused 2025 race, and six from 2026. The alarm levels of both methods were set on the same 149 car races. The earlier check cannot name a sensor, so I gave it a simple vote: 20 seconds after its alarm, blame the sensor left out of the pair that agrees best.

At the planned setting the filters raised 29 false alarms in 76 car races, against 8 for the earlier check. That is not a fair race, so the table and chart use a level at which both raise 8. I added that comparison after seeing the result. Times are typical (median) seconds on the 2025 races:

| Fault | Earlier check, alarm | Filters, alarm | Filters, sensor named |
|---|---|---|---|
| Speed stuck at one value | 3.8 | 6.7 | 6.7 |
| Speed drops to zero | 0.2 | 3.4 | 3.4 |
| Speed reads 5% low | 21.4 | 8.4 | 9.2 |
| Speed drifts by 0.5 km/h each second | 34.9 | 27.4 | 27.4 |
| Speed spikes, one sample in ten | 44.7 | 60.8 | 60.8 |
| Engine speed stuck | 14.0 | 15.4 | 16.4 |
| Engine speed drops to zero | 1.6 | 10.0 | 10.0 |
| Engine speed reads 5% low | 26.6 | 9.6 | 11.7 |
| Engine speed drifts at the same rate | 32.3 | 29.2 | 31.0 |
| Position stuck | Not covered | 5.8 | 5.8 |
| Position drops to zero | Not covered | 4.9 | 4.9 |

Obvious faults are still best left to simple limits, which catch a stuck or dead speed sensor sooner. The two work well together. When the earlier check raised the alarm and the filters only named the sensor, 99% of names were right with no extra false alarms. The simple vote was right 86% of the time.

The filters also give a speed to use in place of the bad one. With the speed sensor reading 5% low, it was typically 1.7 km/h out instead of 10. With the sensor stuck or dead, it was about 8 km/h out.

### Where it fails

- Small errors: at 3% low, the filters named the speed sensor within a minute only 25% of the time, against 55% for the earlier check and vote. At 2% neither is any use, and at the planned setting most of the few names given were wrong.
- Random spikes in engine speed are almost never caught. Position faults that drift or spike are mostly missed too.
- 2026 races: at the planned setting 93% of names were right, but there were 59 false alarms in 41 car races, against 26 for the earlier check.

### The first test failed

An earlier version was tested on 14 other races. It named the right sensor, but raised 60 false alarms in 60 car races from 2025, ten times its target. I used those races to find the causes, so they could no longer count as a test, and the results above come from 16 fresh ones. The first results are kept in [`results/`](results/which-sensor-first-test.csv).

## Method

1. Use one sensor to check another. In a given gear, road speed is a fixed multiple of engine speed. The multiples are learned from each car's opening laps, and a gear is only trusted once it has 200 good samples.
2. Watch for five signs:
    - Simple limits: an impossible jump in speed, or a reading that stays frozen.
    - Engine check: a gap between speed and engine over a few seconds, a small lasting bias, or many scattered bad samples.
3. Allow for quirks in the data. The gear is reported slightly late and the match breaks down under braking, so the check waits two samples and skips braking.
4. Use separate alarm levels for unusual running. Slow laps, and moments just after a low gear, get their own levels. A reading that stays frozen is normal at the pit lane speed limit, but suspicious at racing speed.
5. Set the alarm levels on 89 car races from twelve 2024 rounds, allowing each method the same number of false alarms: one per ten car races.

Every check uses only the past, so it could run live.

## Finding a second opinion

One sensor alone cannot say that it reads 5% low. The engine can, because the gears tie its speed to the road speed.

Public data has no list of sensor failures, so I took real telemetry and broke it with code. That way the moment of failure is known to the sample. Any check looks quick if it may cry wolf, so every method was allowed the same number of false alarms, which makes the times comparable. A test changes the later samples and checks that the earlier warnings stay the same.

The interactive page runs its own copy of the checks. A test compares it with the Python version, and they agree to within one sample.

## Problems I ran into

### Second gear set off false alarms

On new races the engine check raised 12 false alarms where about 3 were allowed. I went through them one by one, and eight came on the lap out of the pits. My first guess was new tyres. The real cause was second gear, which many cars use only out of slow corners. Wheelspin spoiled the few samples there, so the gear was learned wrongly, and the error showed when the car held a steady speed in the pit lane.

A gear now needs 200 good samples before it is trusted. That cut the engine check's false alarms from 28 to 10 in four other 2024 rounds. In the 2025 rounds it made no clear difference: 9 without it and 12 with it, both with levels from 8 rounds.

### The gear arrives late

The reported gear trails the real one by up to two samples, so an ordinary gear change can look like a fault. Each sample is now judged a moment later, against whichever nearby gear fits best. That costs about half a second of warning time.

### One set of limits did not suit all running

A frozen reading is normal at the pit lane speed limit and suspicious at racing speed. With one limit for both, it had to be loose enough for the pit lane, which made it slow everywhere else. Separate levels cut the time to catch a stuck sensor from 5.5 to 3.3 seconds, but they did not reduce the false alarms.

### The page opened on a car that had retired

With saved data the interactive page worked. On the live service it opened on a driver who had stopped on the first lap, so there was nothing to break. It now skips early retirements, and new pages are now tried on live data too.

### Evidence that never faded

In the first test of the filters, all eight cars in Montreal raised a false alarm as soon as watching began. On the car I traced, rough position data on the opening lap had built up evidence against the position feed, and nothing ever cleared it. Watching now starts from zero, and only evidence that builds up faster than it did on the opening laps counts.

### Part throttle looked like an engine fault

Behind a safety car, or while coasting, the engine and road speed can differ by several percent on a healthy car. The filters took that for a fault. They now use the engine only above 60% throttle. For the same number of false alarms, the alarm level could then drop by a third, so real faults were caught sooner.

### The position feed ran a second late

At Suzuka in 2024 my first version put the positions about a second out from the speeds, because it searched too narrow a range and learned from a car parked under a red flag. The delay is now measured only while the car is moving.

### The 2026 feed freezes

Many 2026 false alarms are not the method's mistake. At Suzuka the feed often repeats old readings or goes silent for a moment, and 36 of the 44 alarms there in the first test came within 20 seconds of that. That happens by chance about a quarter of the time. Repeated rows are now dropped, which helped only a little.

## Limits

- Added faults are cleaner than real ones.
- The check in the interactive page cannot tell which sensor has failed. The filters can, but they are not in the page yet.
- The filters assume that only one sensor fails at a time, and that the reported gear is right.
- Public telemetry has about four samples a second. A team sees far more, and could react faster.
- Nothing is checked in the opening laps, in first gear or at low engine speeds. The engine check also skips gears that are rarely used.
- Every method still raises more false alarms than its target on new races.
- Every 2025 round and twelve from 2026 have now been used, so the next change needs other races for a fair test.

## Next steps

Use simple limits for obvious faults and the filters for the rest, then bring the naming to the interactive page.

## Sources

- [OpenF1](https://openf1.org/docs): timing, tyres and car data, sampled about 3.7 times a second, from 2023 on.
- [Sensor Fault Detection and Signal Restoration in Intelligent Vehicles](https://pmc.ncbi.nlm.nih.gov/articles/PMC6695637/) (2019): the wider problem of catching faulty sensors in cars.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
python which_sensor.py
```

The first run downloads the telemetry from [OpenF1](https://openf1.org), which takes several minutes. The checks are in [`src/racelab/sensors.py`](../../src/racelab/sensors.py), and the filters in [`src/racelab/isolate.py`](../../src/racelab/isolate.py). The second script downloads far more, about half an hour's worth.
