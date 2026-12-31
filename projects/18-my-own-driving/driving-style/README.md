# Driving style analysis

_The full notes for one part of [My own driving](../README.md)._

**Question:** which driving habits cost lap time, and in which corners?

**Answer:** at Imola, mostly a rushed Acque Minerali, the fifth of the eight corners I split the lap into. I compared 30 of my laps in a Porsche 911 Cup, driven in the iRacing simulator, each with the quickest lap of its own session. On my quickest laps I came off the throttle later for Acque Minerali, touched the brake more lightly the first time, and got back to full throttle sooner. Tamburello cost nearly as much, but for a different reason in each session. ABS and the length of my line made little difference.

![Seconds lost or gained in each corner of Imola, split by cause](../../../docs/assets/driving-style-causes.png)

## Why it matters

A lap time says how fast a driver was, but not why. Race engineers compare how a driver brakes, turns and gets back on the throttle, lap after lap, to find the corners where practice will pay off most. A simulator is a good place to try this, because it records every pedal and steering movement.

## Results

These are my three quickest sessions at Imola with at least five good laps. The 27 other laps are compared with the three quickest.

| Session | Laps | Quickest | Others, on average | Track |
|---|---|---|---|---|
| 5 February 2026, no. 1 | 14 | 1:40.375 | 0.74 s slower | 20 °C |
| 5 February 2026, no. 2 | 9 | 1:40.723 | 0.53 s slower | 20 °C |
| 1 October 2026 | 7 | 1:40.365 | 0.69 s slower | 18 °C |

| Corner | Time lost | Laps that lost time | Where it came from |
|---|---|---|---|
| 1 Tamburello | 0.14 s | 89% | No single cause: early lifting in one session, brake pressure in the other two |
| 2 Villeneuve | 0.10 s | 89% | Arriving slower, in all three sessions |
| 3 Tosa | 0.08 s | 81% | Arriving slower from Villeneuve, in two sessions |
| 4 Piratella | 0.05 s | 63% | Lifting and braking early, in all three |
| 5 Acque Minerali | 0.15 s | 93% | Lifting and braking early, then late to full throttle, in all three |
| 6 Variante Alta | 0.05 s | 70% | Mixed |
| 7 Rivazza 1 | 0.04 s | 63% | Arriving slower, in all three |
| 8 Rivazza 2 | 0.05 s | 63% | Mixed, and quicker than the best lap in October |

![Average time lost in each corner, for each of the three sessions](../../../docs/assets/driving-style.png)

The chart leaves out any corner where the car ran off the track, so a few of its averages differ slightly from the table.

### What went wrong at Acque Minerali?

The corner is braked for twice. In every session, the quickest lap started the first touch later and pressed more lightly:

| Session | Came off the throttle | First brake peak | Full throttle |
|---|---|---|---|
| 5 February, no. 1 | 6 m too early | 37% against 29% | At the same place |
| 5 February, no. 2 | 2 m too early | 35% against 30% | 8 m later |
| 1 October | 2 m too early | 27% against 22% | 4 m later |

These are the middle values of the other laps, against the quickest lap. The quickest laps were 1 to 2 km/h *slower* in the middle of the corner, but got the car pointed at the exit sooner.

![Speed, pedals, steering, time lost and line through Acque Minerali](../../../docs/assets/driving-style-corner.png)

### Was it ABS?

Hardly. In a straight line the car slowed about as well with ABS working up to 70% of the pedal, and 3 to 6% less above that:

| Brake pedal | Slowing, ABS off | Slowing, ABS on |
|---|---|---|
| 60 to 70% | 1.59 g | 1.60 g |
| 70 to 80% | 1.75 g | 1.69 g |
| Over 80% | 1.88 g | 1.77 g |

The quickest laps used ABS about as much as the others: 6.1 seconds a lap against 6.0.

### Was it the line?

Not its length, which cost 0.02 seconds at most in any corner. At Villeneuve the quickest laps turned about 4% less tightly, which allows more speed. Elsewhere the difference in the middle of the corner was 3% or less, apart from Variante Alta, where the turn changes direction and the measure is unreliable.

### Which habits go with time?

Across all 30 laps, allowing for fuel, these stood out:

| Corner | Habit | Time in that corner |
|---|---|---|
| Acque Minerali | Full throttle 9 m later | 0.06 s slower (0.02 to 0.11) |
| Villeneuve | 2.6 km/h more at the slowest point | 0.06 s quicker (0.03 to 0.10) |
| Piratella | 2.3 km/h more at the slowest point | 0.04 s quicker (0.01 to 0.05) |
| Piratella | Braking 4.5 m earlier | 0.03 s slower (0.00 to 0.05) |
| Tosa | One more steering correction | 0.03 s slower (0.00 to 0.05) |

The brackets are 99% intervals, the range the true value should almost always fall in. They are wide on purpose, because 80 pairs of habit and corner were tried.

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
- **Time lost:** how far each lap is from the quickest lap of the same session, corner by corner.
- **Causes:** how much of the time lost came from each thing the driver did differently.
- **Habits:** what the quicker trips through each corner have in common.

## Method

1. **Choose fair laps.** The three sessions with the quickest laps, in one car on one layout, with at least five laps each. Laps more than 1.5% off their session's best are left out, as they usually hold a mistake. A corner where the car leaves the track is left out of the habits.
2. **Check the clock.** The lap files have no clock column, so time comes from the sampling rate. That rate is checked against the distance between GPS positions.
3. **Find the corners** from dips in the typical speed, and split the lap between them.
4. **Place each event between samples**, so the braking point is not rounded to the nearest one.
5. **Split the time lost by cause.** At each metre, one lap is slower either because it travels further or because it is going slower. Any speed difference is the sum of everything done differently since the corner began, so each metre of it goes to the pedal that differed there. The causes add up exactly to the time lost.
6. **Separate the driver from the car.** What each brake pressure does is learned from every lap, so harder braking can be told apart from the car slowing differently at the same pressure.
7. **Link habits to time.** Each corner is compared only with itself, and each lap only with its own session. The effect of fuel load is taken out first. The intervals come from redrawing laps at random.

## How it was tested

The tests use made-up laps, where every braking point and correction is known. The method placed braking and throttle points within 3 metres, and slowest speeds within 1.5 km/h. It counted every steering correction and throttle lift correctly. The split by cause was checked on a simulated car where one thing was changed at a time, and it blamed the right one each time. No made-up results are shown on this site.

## How I built it

1. **Made-up laps first.** I built the method before I had any real files, on laps where I had chosen every braking point myself.
2. **Real files next,** exported by hand from Garage 61, to see what the made-up ones had missed.
3. **Then straight from the service.** Once Garage 61 approved access, the laps came with their fuel load and track temperature. That changed the conclusion, as described below.
4. **Ask why, not only where.** The first charts showed which corner lost time. I then split that time by cause, so that the causes add up exactly and nothing is left unexplained.
5. **Keep it private.** The code asks only for my own laps, stores the files outside the repository, and publishes only measures and charts.

## Problems I ran into

### My first finding was wrong

The first version of this page blamed heavy braking at Tamburello, from five laps against a best lap set in another session. The lap records later showed that the comparison was unfair. Those five laps came from a long run that looks like a race, on a track 3 °C warmer, and all of them carried more fuel. I replaced the finding and changed the method, so that a lap is now only ever compared with laps from its own session. With conditions matched, the speed in the middle of Tamburello is the same on the quickest laps as on the others.

### Real laps were messier than made-up ones

Three things broke the first version:

- **Stray samples.** A file can hold a sample or two from the next lap, which made the lap look as if it jumped back to the start.
- **Downshift blips.** The throttle opens briefly at each downshift while the car is still braking. That is not getting back on the power.
- **Chicanes.** The wheel turns one way and then the other, which counted as a steering correction. Each direction is now measured separately.

The stray samples and the blips each have their own test.

### There was no clock

The files list samples but no times. iRacing records 60 samples a second, so time comes from counting them. I check that rate against the distance between GPS positions before trusting it.

### Too many habits to test

With 80 pairs of habit and corner, a few would look important by luck. I used wider 99% ranges, compared each corner only with itself, and took out the effect of fuel first.

## Limits

- **One quickest lap per session** sets the standard, so its own quirks count too. A cause is more believable where all three sessions agree.
- **Fuel:** the quickest lap often had less on board, by 6 to 21 litres on average. That explains a little of the time lost in every corner.
- **Read the four braking columns together.** They often cancel: a car that arrives slower also needs less braking.
- **Slow arrival** starts with the corner before, so a better exit from Tamburello may also help Villeneuve.
- **Links are not causes.** A quick lap may brake later because it did something else well.
- **Only corners that slow the car by at least 14 km/h are found.** Flat-out bends are skipped.
- **Some corrections are missed**, when the wheel is already being straightened quickly.
- **It is a simulator.** The habits are real, but the car, tyres and track are modelled.

## Next steps

Drive one session with two sets of laps: five as normal, then five coming off the throttle later for Acque Minerali with a lighter first touch of the brake. With the same conditions for both, any time gained comes from the driving. I have left out a comparison with a much quicker driver, because their track and weather would not match mine.

## Reproduce it

Install the repo as described in the [main README](../../../README.md). With a Garage 61 API application approved for `driving_data`, set your access token as `GARAGE61_TOKEN`, never save it in the repository, and from this folder run:

```bash
python run.py --track "Dino Ferrari Grand Prix" --car "911 Cup (992.2)"
```

It asks only for your own laps, and downloads each one once. Without the API, export at least five laps from one session as CSV files and run `python run.py --laps path/to/laps`.

To see the charts without any laps, `python run.py --made-up some/folder` draws a labelled preview from made-up ones. Lap files are never published, only measures and charts. The method is in [`src/racelab/driving.py`](../../../src/racelab/driving.py) and [`src/racelab/breakdown.py`](../../../src/racelab/breakdown.py).
