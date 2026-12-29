# Sensor anomaly detection

**Question:** how quickly can a failing sensor be caught without false alarms?

**Answer:** a car's speed sensor can be checked against its engine. Added to simple limits, that typically caught a stuck sensor in 6 seconds, a 5% error in 19 and a slow drift in 30. Simple limits alone missed almost all of the last two. The cost was one false alarm per car in about every two races, which is still five times the target. Brief spikes are hard to catch.

![Share of faults caught within a minute](../../docs/assets/sensor-anomaly.png)

## Why it matters

A failing sensor can end a race or hide a real fault. Too many false alarms are just as harmful, because engineers stop listening.

## Method

1. **Use one sensor to check another.** In a given gear, road speed is a fixed multiple of engine speed. The multiples are learned from each car's opening laps, and a gear is only trusted once it has 200 good samples.
2. **Watch for five signs:**
    - Simple limits: an impossible jump in speed, or a reading that stays frozen.
    - Engine check: a gap between speed and engine over a few seconds, a small lasting bias, or many scattered bad samples.
3. **Allow for quirks in the data.** The gear is reported slightly late and the match breaks down under braking, so the check waits two samples and skips braking.
4. **Set the alarm levels** on 61 car races from eight 2024 rounds, allowing each method the same number of false alarms: one per ten car races.

Every check uses only the past, so it could run live.

## How it was tested

The telemetry is real. The faults are added by code, so the right answer is known. Five faults of each kind were added to each of 28 car races from four other 2024 rounds (Baku, Mexico City, Yas Marina and Zandvoort), giving 140 of each. These rounds were not looked at until the method was final.

Typical (median) seconds until the alarm:

| Fault | Simple limits | Engine check | Both together |
|---|---|---|---|
| Stuck at one value | 11.9 | 5.5 | 5.6 |
| Drops out to zero | 0.3 | 1.6 | 0.3 |
| Reads 5% low | Almost never caught | 18.5 | 19.2 |
| Drifts by 0.5 km/h each second | Almost never caught | 30.1 | 30.1 |
| One sample in ten spikes by 20 to 60 km/h | 44.5 | Mostly missed | 77.2 |

For spikes, both together caught 65% within two minutes, against 84% for simple limits alone.

## Cutting the false alarms

The first version raised 12 false alarms in 31 car races. Two were real trouble: on lap 64 in Austria, the alarm went off for both Max Verstappen and Lando Norris, on the lap they collided. Eight came around pit stops.

The cause was second gear. At many circuits it is only used out of slow corners, where wheelspin spoils the few samples there are, so its multiple was learned wrongly. The error showed up when the car then held a steady 80 km/h in second gear in the pit lane. The fix is to skip any gear without enough good samples.

False alarms in the four new rounds, with a target of about 3 for each method:

| Method | First version | Now |
|---|---|---|
| Simple limits | 6 | 6 |
| Engine check | 28 | 10 |
| Both together | 30 | 14 |

The fix removed about half to two thirds of them, but every method still raises more than its target on new races. Four of the remaining 14 came from one car at Zandvoort, and four from the last lap in Baku.

## Limits

- **Added faults are cleaner than real ones**, and only the speed sensor is tested.
- The check cannot tell which sensor has failed. A bad engine speed reading would look the same.
- Public telemetry has about four samples a second. A team sees far more, and could react faster.
- Nothing is checked in the opening laps, in first gear or at low engine speeds. The engine check also skips gears that are rarely used.
- The four test rounds are from the same season as those used to set the levels.

## Next steps

Set separate alarm levels for unusual running, such as wheelspin and slow laps, and test them on another season.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads the telemetry from [OpenF1](https://openf1.org), which takes several minutes. The checks are in [`src/racelab/sensors.py`](../../src/racelab/sensors.py).
