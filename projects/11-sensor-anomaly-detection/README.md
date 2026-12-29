# Sensor anomaly detection

**Question:** how quickly can a failing sensor be caught without false alarms?

**Answer:** a car's speed sensor can be checked against its engine. That caught a stuck sensor in about 5 seconds, a 5% error in 15 and a slow drift in 28, with one false alarm per car in about every three races. Simple limits missed the last two completely. Brief spikes are still hard to catch.

![Share of faults caught within a minute](../../docs/assets/sensor-anomaly.png)

## Why it matters

A failing sensor can end a race or hide a real fault. Too many false alarms are just as harmful, because engineers stop listening.

## Method

1. **Use one sensor to check another.** In a given gear, road speed is a fixed multiple of engine speed. The multiples are learned from each car's opening laps.
2. **Watch for five signs:**
   - Simple limits: an impossible jump in speed, or a reading that stays frozen.
   - Engine check: a gap between speed and engine over a few seconds, a small lasting bias, or many scattered bad samples.
3. **Allow for quirks in the data.** The gear is reported slightly late and the match breaks down under braking, so the check waits two samples and skips braking.
4. **Set the alarm levels** on 30 cars from four 2024 races, allowing each method the same number of false alarms: one per ten car races.

Every check uses only the past, so it could run live.

## How it was tested

The telemetry is real. The faults are added by code, so the right answer is known. Five faults of each kind were added to each of 31 cars from four other 2024 races, giving 155 of each.

Typical (median) seconds until the alarm:

| Fault | Simple limits | Engine check | Both together |
|---|---|---|---|
| Stuck at one value | 12.1 | 4.7 | 4.7 |
| Drops out to zero | 0.2 | 1.4 | 0.2 |
| Reads 5% low | Never caught | 15.4 | 15.5 |
| Drifts by 0.5 km/h each second | Never caught | 28.0 | 28.0 |
| One sample in ten spikes by 20 to 60 km/h | 44.3 | Mostly missed | 85.1 |

For spikes, both together caught 68% within two minutes, against 86% for simple limits alone.

## The false alarms

On the test races, simple limits raised 3 false alarms, as intended. The engine check raised 12, four times its allowance, so the comparison above flatters it.

Looking at each one was revealing:

- **Two were real trouble.** On lap 64 in Austria, the alarm went off for both Max Verstappen and Lando Norris, on the lap they collided.
- **Eight came on the lap out of the pits.** Leaving the pits, or new tyres, may briefly change the link between engine and road speed.
- The other two came on laps 65 and 66 in Austria, one of them Verstappen's second lap after stopping again.

The levels were not changed after seeing this.

## Limits

- **Added faults are cleaner than real ones**, and only the speed sensor is tested.
- The check cannot tell which sensor has failed. A bad engine speed reading would look the same.
- Public telemetry has about four samples a second. A team sees far more, and could react faster.
- Nothing is checked in the opening laps, in first gear or at low engine speeds.
- The four test races are from the same season as those used to set the levels.

## Next steps

Relearn the match after each pit stop, then test that on races not used here.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads the telemetry from [OpenF1](https://openf1.org), which takes several minutes. The checks are in [`src/racelab/sensors.py`](../../src/racelab/sensors.py).
