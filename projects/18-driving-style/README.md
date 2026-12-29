# Driving style analysis

**Question:** which driving habits cost lap time, and in which corners?

**Answer:** none yet. The analysis is built and tested, and is waiting for real laps. They will be my own, driven in the iRacing simulator and recorded by [Garage 61](https://garage61.net), a service that stores drivers' telemetry.

## Why it matters

A lap time says how fast a driver was, but not why. Race engineers compare how a driver brakes, turns and gets back on the throttle, lap after lap, to find the corners where practice will pay off most. A simulator is a good place to try this, because it records every pedal and steering movement.

## What it measures

For every corner of every lap:

| Stage | Measures |
|---|---|
| Braking | Where it starts, how hard, and how long the release takes |
| Turning in | Time spent braking while turning, and steering corrections |
| Middle | Slowest speed, and time on neither pedal |
| Exit | Where the throttle goes on, where it is fully open, and any lifts |

The same corner is then compared across laps to show three things:

- **Repeatability:** how much each measure changes from lap to lap.
- **Time within reach:** how far the driver's typical time through a corner is from their own best.
- **Habits:** what the quicker trips through each corner have in common.

## Method

1. **Choose fair laps.** Only full laps within 3% of the best, in one car at one circuit. At least five are needed. If the car leaves the track, that corner is left out but the rest of the lap is kept. Fetched laps all come from the latest session, so conditions are similar.
2. **Check the clock.** The lap files have no clock column, so time comes from the sampling rate. That rate is checked against the distance between GPS positions.
3. **Find the corners** from dips in the typical speed, and split the lap between them.
4. **Place each event between samples**, so the braking point is not rounded to the nearest one.
5. **Link habits to time.** Each corner is compared only with itself. The 95% intervals come from redrawing whole laps at random.

## How it was tested

The tests use made-up laps, where every braking point and correction is known. The method placed braking and throttle points within 3 metres, and slowest speeds within 1.5 km/h. It counted every steering correction and throttle lift correctly. Made-up laps are tidier than real ones, so real laps could be harder to read. No made-up results are shown on this site.

## Limits

- **Links are not causes.** A quick lap may brake later because it did something else well.
- **Best times flatter.** With few laps, the best time through a corner is partly luck, so time within reach is a guide and not a promise.
- **Only corners that slow the car by at least 14 km/h are found.** Flat-out bends are skipped.
- **Some corrections are missed**, when the wheel is already being straightened quickly.
- **It is a simulator.** The habits are real, but the car, tyres and track are modelled.

## Next steps

Run it on a session of real laps, then compare with a quicker driver who has agreed to share theirs.

## Reproduce it

Install the repo as described in the [main README](../../README.md). Export at least five laps of one car and circuit from Garage 61 as CSV files, put them in a folder, and from this folder run:

```bash
python run.py --laps path/to/laps
```

With a Garage 61 API application approved for `driving_data`, the laps can be fetched instead. The access token is read from `GARAGE61_TOKEN`, and must never be saved in the repository:

```bash
python run.py --track "Mount Panorama" --car "Supercar"
```

To see the charts without any laps, `python run.py --made-up some/folder` draws a labelled preview from made-up ones. Lap files are never published, only measures and charts. The method is in [`src/racelab/driving.py`](../../src/racelab/driving.py).
