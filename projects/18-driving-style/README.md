# Driving style analysis

**Question:** which driving habits cost lap time, and in which corners?

**Answer:** in this first set of laps, mostly slowing too much for Tamburello, the first corner. I compared five of my laps of Imola in a Porsche 911 Cup, driven in the iRacing simulator, with my best lap there. That lap came from another session, where the grip may have been different, so I also compared four of them with the quickest lap of their own session. Both put the biggest loss at Tamburello, and both show that braking harder at Piratella cost time. ABS was not the reason.

![Seconds lost or gained in each corner of Imola, split by cause](../../docs/assets/driving-style-causes.png)

## Why it matters

A lap time says how fast a driver was, but not why. Race engineers compare how a driver brakes, turns and gets back on the throttle, lap after lap, to find the corners where practice will pay off most. A simulator is a good place to try this, because it records every pedal and steering movement.

## Results

The five laps averaged 1.36 seconds slower than my best, a 1:40.365 from another session. The table and the chart above it use averages. The next chart shows the middle value of the five laps, so its times differ by a few hundredths.

| Corner | Time lost | Where it came from |
|---|---|---|
| 1 Tamburello | 0.40 s | **Brake pressure.** Peak of 78% against 59%, on every lap |
| 2 Villeneuve | 0.20 s | **Slow arrival** on three of the five laps, and less grip used in the middle |
| 3 Tosa | 0.14 s | **Slow arrival** from Villeneuve on every lap, then less throttle on the way out |
| 4 Piratella | 0.21 s | **Brake pressure.** Peak of 69% against 54%, on every lap |
| 5 Acque Minerali | 0.12 s | **Slow arrival** from Piratella on every lap |
| 6 Variante Alta | 0.17 s | **Less throttle** on the way out, on every lap |
| 7 Rivazza 1 | 0.13 s | **Slow arrival.** Braking about 9 metres earlier cost time too, but braking more gently won it back |
| 8 Rivazza 2 | None | Coasting cost 0.20 s, and earlier throttle won it back |

![Time lost in each corner, and slowest speed in each corner against the best lap](../../docs/assets/driving-style.png)

### Would different conditions explain it?

Partly, perhaps. The quickest lap of the same session, a 1:41.177, should have had much the same weather and track, so it is the fairer comparison. The other four laps averaged 0.68 seconds slower than it.

![Seconds lost or gained in each corner against the quickest lap of the same session](../../docs/assets/driving-style-same-session.png)

- **Holds up:** Tamburello is still the biggest loss, at 0.36 of the 0.68 seconds. Laps that slowed more there took longer through the corner. The slowest speed was 121 km/h on the quickest lap and 108 km/h on the slowest. Harder braking at Piratella cost time on all four laps, though other things won most of it back.
- **Changes:** the reason at Tamburello. Against this lap, the time went on coming off the throttle earlier and then coasting, not on brake pressure.
- **Can't be settled:** whether my best lap had more grip to use. The car pulled just as hard on the straights in both sessions, but it cornered harder on the best lap. That could be the driver or the track.

### Was it the brakes?

Yes, at Tamburello and Piratella, against my best lap. At Tamburello I started braking about 9 metres later, which gained a little, then pressed harder and kept slowing the car after it was slow enough. The laps are level with my best until about 50 metres before the slowest point, and lose time from there on.

![Speed, pedals, steering, time lost and line through Tamburello](../../docs/assets/driving-style-corner.png)

### Was it ABS?

No. In a straight line the car slowed just as well with ABS working:

| Brake pedal | Slowing, ABS off | Slowing, ABS on |
|---|---|---|
| 50 to 60% | 1.40 g | 1.38 g |
| 60 to 70% | 1.58 g | 1.56 g |
| 70 to 80% | 1.72 g | 1.73 g |

*When* ABS worked does show a change in style. On the best lap it was active for 5.3 seconds while turning and almost never in a straight line. On these laps it was active for 2.9 seconds while turning and 1.0 in a straight line. The best lap used the tyres' grip to slow and turn together, and these laps used more of it before the corner.

### Was it the line?

Only at Tamburello. The five laps drove no further than the best lap: line length cost 0.05 seconds at most in any corner. But a tighter turn also limits speed:

- **Tamburello:** the turn at the slowest point was about 10% tighter on average, with nearly the same sideways grip (1.54 g against 1.57 g). That tighter turn explains most of the speed missing in the middle.
- **Piratella and Villeneuve:** the turn was about as tight, but I used less grip on average (1.71 g against 1.81 g, and 1.54 g against 1.63 g). That may be speed left unused, or a track with less grip in that session.

### Within the five laps

The quicker trips through a corner also carried more speed. An extra 2 km/h went with about 0.07 seconds less in that corner (95% interval 0.03 to 0.09).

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
- **Causes:** how much of the time lost came from each thing the driver did differently.
- **Habits:** what the quicker trips through each corner have in common.

## Method

1. **Choose fair laps.** Only full laps within 2% of the best, in one car at one circuit. At least five are needed. If the car leaves the track, that corner is left out but the rest of the lap is kept. Fetched laps all come from the latest session, so conditions are similar.
2. **Check the clock.** The lap files have no clock column, so time comes from the sampling rate. That rate is checked against the distance between GPS positions.
3. **Find the corners** from dips in the typical speed, and split the lap between them.
4. **Place each event between samples**, so the braking point is not rounded to the nearest one.
5. **Split the time lost by cause.** At each metre, one lap is slower either because it travels further or because it is going slower. Any speed difference is the sum of everything done differently since the corner began, so each metre of it goes to the pedal that differed there. The causes add up exactly to the time lost.
6. **Separate the driver from the car.** What each brake pressure does is learned from every lap, so harder braking can be told apart from the car slowing differently at the same pressure.
7. **Link habits to time.** Each corner is compared only with itself, and each lap with its own average, so tyres warming up do not look like a habit. The 95% intervals come from redrawing whole laps at random.

## How it was tested

The tests use made-up laps, where every braking point and correction is known. The method placed braking and throttle points within 3 metres, and slowest speeds within 1.5 km/h. It counted every steering correction and throttle lift correctly. Real laps then showed up three things the made-up ones lacked, including downshift blips and chicanes, and the method was corrected for them. The split by cause was checked on a simulated car where one thing was changed at a time, and it blamed the right one each time. No made-up results are shown on this site.

## Limits

- **Few laps:** five laps from one session, against one best lap. Two more were left out for being over 2% slower, one with a big mistake at Tosa.
- **Read the four braking columns together.** They often cancel: a car that arrives slower also needs less braking.
- **Slow arrival** can start with the corner before, so fixing Tamburello may also help Villeneuve.
- **Different sessions:** the best lap was driven in another session, so weather, tyres, fuel or car setup could explain part of the gap. That is why the laps are also compared within one session. The brake pedal gave the same slowing in both sessions, so its calibration is not the reason. The files don't show whether other cars were nearby, and one lap approached Tamburello about 5 metres off the usual line.
- **Links are not causes.** A quick lap may brake later because it did something else well.
- **Only corners that slow the car by at least 14 km/h are found.** Flat-out bends are skipped.
- **Some corrections are missed**, when the wheel is already being straightened quickly.
- **It is a simulator.** The habits are real, but the car, tyres and track are modelled.

## Next steps

Drive one session with two sets of laps: five as normal, then five staying on the throttle longer into Tamburello and braking more gently there and at Piratella. With the same conditions for both, any time gained comes from the driving. I have left out a comparison with a much quicker driver, because their track and weather would not match mine.

## Reproduce it

Install the repo as described in the [main README](../../README.md). Export at least five laps of one car and circuit from Garage 61 as CSV files, put them in a folder, and from this folder run:

```bash
python run.py --laps path/to/laps --reference path/to/best-lap.csv
```

With a Garage 61 API application approved for `driving_data`, the laps can be fetched instead. The access token is read from `GARAGE61_TOKEN`, and must never be saved in the repository:

```bash
python run.py --track "Mount Panorama" --car "Supercar"
```

To see the charts without any laps, `python run.py --made-up some/folder` draws a labelled preview from made-up ones. Lap files are never published, only measures and charts. The method is in [`src/racelab/driving.py`](../../src/racelab/driving.py) and [`src/racelab/breakdown.py`](../../src/racelab/breakdown.py).
