# Sensor anomaly detection

**Question:** how quickly can a failing sensor be caught without false alarms?

**Answer:** a car's speed sensor can be checked against its engine. Added to simple limits, that typically caught a stuck sensor in 3 seconds, a 5% error in 18 and a slow drift in 31, in a season it had never seen. Simple limits alone missed almost all of the last two. The cost was one false alarm per car in about every five races, twice the target.

![Share of faults caught within a minute](../../docs/assets/sensor-anomaly.png)

[Break a sensor yourself](../../docs/sensor-check/index.html).

## Why it matters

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

## Did separate levels help?

Yes, in speed. With both checks together, against one set of levels from the same 2024 races:

| | One set of levels | Separate levels |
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

## Method

1. **Use one sensor to check another.** In a given gear, road speed is a fixed multiple of engine speed. The multiples are learned from each car's opening laps, and a gear is only trusted once it has 200 good samples.
2. **Watch for five signs:**
    - Simple limits: an impossible jump in speed, or a reading that stays frozen.
    - Engine check: a gap between speed and engine over a few seconds, a small lasting bias, or many scattered bad samples.
3. **Allow for quirks in the data.** The gear is reported slightly late and the match breaks down under braking, so the check waits two samples and skips braking.
4. **Use separate alarm levels for unusual running.** Slow laps, and moments just after a low gear, get their own levels. A reading that stays frozen is normal at the pit lane speed limit, but suspicious at racing speed.
5. **Set the alarm levels** on 89 car races from twelve 2024 rounds, allowing each method the same number of false alarms: one per ten car races.

Every check uses only the past, so it could run live.

## How I built it

1. **Find a second opinion.** One sensor alone cannot say that it reads 5% low. The engine can, because the gears tie its speed to the road speed.
2. **Real laps, added faults.** Public data has no list of sensor failures. I took real telemetry and broke it with code, so the moment of failure is known to the sample.
3. **Give every method the same budget.** Any check looks quick if it may cry wolf. Alarm levels were set so that each method was allowed the same number of false alarms, which makes the times comparable.
4. **Never look ahead.** A test changes the later samples and checks that the earlier warnings stay the same.
5. **Rebuild it for the browser.** The interactive page runs its own copy of the checks. A test compares it with the Python version, and they agree to within one sample.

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

## Limits

- **Added faults are cleaner than real ones**, and only the speed sensor is tested.
- The check cannot tell which sensor has failed. A bad engine speed reading would look the same.
- Public telemetry has about four samples a second. A team sees far more, and could react faster.
- Nothing is checked in the opening laps, in first gear or at low engine speeds. The engine check also skips gears that are rarely used.
- Every method still raises more false alarms than its target on new races.
- The 2025 rounds have now been used, so the next change needs other races for a fair test.

## Next steps

Cover a second sensor, such as engine speed or throttle, so that the check can say which one has failed.

## Sources

- [OpenF1](https://openf1.org/docs): timing, tyres and car data, sampled about 3.7 times a second, from 2023 on.
- [Sensor Fault Detection and Signal Restoration in Intelligent Vehicles](https://pmc.ncbi.nlm.nih.gov/articles/PMC6695637/) (2019): the wider problem of catching faulty sensors in cars.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads the telemetry from [OpenF1](https://openf1.org), which takes several minutes. The checks are in [`src/racelab/sensors.py`](../../src/racelab/sensors.py).
