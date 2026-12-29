# Driving style analysis

**Question:** which driving habits cost lap time, and in which corners?

**Answer:** in this first set of laps, slowing down too much. I compared six of my laps of Imola in a Porsche 911 Cup, driven in the iRacing simulator, with my best lap there. The biggest losses were at Tamburello, where I was typically 8 km/h slower through the corner, and Piratella, where I was 7 km/h slower. I braked harder at both: about 8 metres later at Tamburello, and at the same place at Piratella.

![Speed round the lap, time lost in each corner, and slowest speed in each corner against the best lap](../../docs/assets/driving-style.png)

## Why it matters

A lap time says how fast a driver was, but not why. Race engineers compare how a driver brakes, turns and gets back on the throttle, lap after lap, to find the corners where practice will pay off most. A simulator is a good place to try this, because it records every pedal and steering movement.

## Results

The six laps were typically 1.4 seconds slower than my best, a 1:40.365 from another session.

| Corner | Typical time lost | Slowest speed: typical, best lap | Peak brake: typical, best lap |
|---|---|---|---|
| 1 Tamburello | 0.33 s | 117, 124 km/h | 76%, 59% |
| 2 Villeneuve | 0.20 s | 125, 130 km/h | 64%, 45% |
| 3 Tosa | 0.15 s | 84, 83 km/h | 65%, 59% |
| 4 Piratella | 0.24 s | 133, 140 km/h | 72%, 54% |
| 5 Acque Minerali | 0.12 s | 104, 103 km/h | 57%, 48% |
| 6 Variante Alta | 0.21 s | 86, 87 km/h | 74%, 69% |
| 7 Rivazza 1 | 0.14 s | 97, 97 km/h | 70%, 70% |
| 8 Rivazza 2 | None | 109, 113 km/h | 19%, 18% |

- **Too slow in the middle:** all six laps were slower than the best lap at the slowest point of Tamburello, Villeneuve and Piratella. Those three make up over half the time lost.
- **More coasting:** I typically spent longer on neither pedal in every corner than on the best lap.
- **Within the six laps**, the quicker trips through a corner also carried more speed. An extra 3 km/h went with about 0.06 seconds less in that corner (95% interval 0.03 to 0.12). None of the other measures showed a clear link.

![Speed, brake, throttle and steering through Tamburello on six laps and the best lap](../../docs/assets/driving-style-corner.png)

At Tamburello, the best lap starts braking slightly earlier and uses one steady push of the brake. The other laps mostly brake harder, and several change pressure part way through. The short throttle spikes are blips for each downshift.

## What it measures

For every corner of every lap:

| Stage | Measures |
|---|---|
| Braking | Where it starts, how hard, and how long the release takes |
| Turning in | Time spent braking while turning, and steering corrections |
| Middle | Slowest speed, and time on neither pedal |
| Exit | Where the throttle goes on, where it is fully open, and any lifts |

The laps come from [Garage 61](https://garage61.net), a service that stores drivers' telemetry. The same corner is compared across laps to show:

- **Repeatability:** how much each measure changes from lap to lap.
- **Time lost:** how far the typical time through a corner is from the driver's best lap.
- **Habits:** what the quicker trips through each corner have in common.

## Method

1. **Choose fair laps.** Only full laps within 3% of the best, in one car at one circuit. At least five are needed. If the car leaves the track, that corner is left out but the rest of the lap is kept. Fetched laps all come from the latest session, so conditions are similar.
2. **Check the clock.** The lap files have no clock column, so time comes from the sampling rate. That rate is checked against the distance between GPS positions.
3. **Find the corners** from dips in the typical speed, and split the lap between them.
4. **Place each event between samples**, so the braking point is not rounded to the nearest one.
5. **Link habits to time.** Each corner is compared only with itself, and each lap with its own average, so tyres warming up do not look like a habit. The 95% intervals come from redrawing whole laps at random.

## How it was tested

The tests use made-up laps, where every braking point and correction is known. The method placed braking and throttle points within 3 metres, and slowest speeds within 1.5 km/h. It counted every steering correction and throttle lift correctly. Real laps then showed up three things the made-up ones lacked, including downshift blips and chicanes, and the method was corrected for them. No made-up results are shown on this site.

## Limits

- **Few laps:** six laps from one session, against one best lap. A seventh was too slow to be a fair sample.
- **Different sessions:** the best lap was driven in another session, so weather, tyres, fuel, car setup or brake pedal settings could explain part of the gap. The files don't show whether other cars were nearby.
- **Links are not causes.** A quick lap may brake later because it did something else well.
- **Only corners that slow the car by at least 14 km/h are found.** Flat-out bends are skipped.
- **Some corrections are missed**, when the wheel is already being straightened quickly.
- **It is a simulator.** The habits are real, but the car, tyres and track are modelled.

## Next steps

Drive a session that brakes more gently for Tamburello and Piratella, and see whether the time comes back. Then compare with a quicker driver who has agreed to share their laps.

## Reproduce it

Install the repo as described in the [main README](../../README.md). Export at least five laps of one car and circuit from Garage 61 as CSV files, put them in a folder, and from this folder run:

```bash
python run.py --laps path/to/laps --reference path/to/best-lap.csv
```

With a Garage 61 API application approved for `driving_data`, the laps can be fetched instead. The access token is read from `GARAGE61_TOKEN`, and must never be saved in the repository:

```bash
python run.py --track "Mount Panorama" --car "Supercar"
```

To see the charts without any laps, `python run.py --made-up some/folder` draws a labelled preview from made-up ones. Lap files are never published, only measures and charts. The method is in [`src/racelab/driving.py`](../../src/racelab/driving.py).
