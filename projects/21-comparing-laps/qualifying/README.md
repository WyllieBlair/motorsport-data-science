# Qualifying telemetry comparison

_The full notes for one part of [Comparing laps](../README.md)._

**Question:** where on the lap does one driver gain time on another?

**Answer:** mostly at low speed, but rarely in the same place twice. Across 62 dry qualifying sessions from 2023 to 2025, the quicker of two teammates found 67% of the gap below 220 km/h, where only 44% of the lap time is spent. Where exactly each driver gains is hardly ever a habit: only about 4% of it repeats from one weekend to the next.

![Speed, running gap and circuit map for Norris and Piastri at Monza in 2024](../../../docs/assets/qualifying-telemetry.png)

At Monza, 0.109 seconds separated the front two. Norris did not lead all the way: Piastri was ahead for much of the lap, and Norris won pole in the last two corners.

## Why it matters

Teammates drive the same type of car, so where one gains on the other says something about driving. It also shows a driver where the time is.

## Results

![Share of the gap between teammates and of lap time in four speed bands](../../../docs/assets/qualifying-telemetry-season.png)

1,151 comparisons of teammates. Each pair is compared in every part of qualifying that both drivers reached (Q1, Q2 and Q3).

| Part of the lap | Share of lap time | Share of the gap | 95% interval |
|---|---|---|---|
| Under 150 km/h | 21% | 31% | 27% to 35% |
| 150 to 220 km/h | 23% | 36% | 33% to 39% |
| 220 to 280 km/h | 30% | 24% | 22% to 26% |
| Over 280 km/h | 26% | 9% | 7% to 12% |

The pattern holds in every season. The share found below 220 km/h was 71% in 2023, 70% in 2024 and 60% in 2025.

Between the front two on the grid, who often drive different cars, 21% of the gap was above 280 km/h, against 9% for teammates. That fits cars differing in power and drag, but the interval runs from 10% to 34%, so it is only a hint.

## Habit or one-off?

A gain that a driver makes at every circuit is a habit. One that shows up in Q1 and Q3 of the same weekend, but not at the next race, belongs to that circuit or car set-up. One that never repeats is a mistake, a gust of wind or a measuring error. This test first takes out the overall gap, and then asks how much of what is left repeats.

![How much of the differences between teammates repeats, and the two strengths that held up across weekends](../../../docs/assets/qualifying-telemetry-habits.png)

- **One lap only: 66%.** Most of the detail in any single comparison will not be there next time. Measuring error accounts for about 24 of those 66 points.
- **One weekend: 30%.** Drivers do repeat themselves between Q1 and Q3 at the same circuit.
- **Every weekend: 4%,** with an interval from 2% to 8%.

Of 80 possible strengths checked, across 20 pairs of teammates, two were clear enough not to be luck. Over 40 weekends in 2023 and 2024, Hamilton gained about 0.05 seconds a lap on Russell between 220 and 280 km/h, and about the same above 280, beyond the usual share of the gap. The telemetry cannot say whether that was driving or a set-up with less wing.

The practical lesson is not to judge a driver from one pair of speed traces. The chart at the top of this page shows what happened on two laps at Monza, not how those two drivers always differ.

## Method

1. **Measure distance:** add up speed over time to get the shape of the lap, and use position samples to stop it drifting. All laps of a session share one reference line, made from their pooled positions.
2. **Fix the clock:** the telemetry clock disagrees with official timing by a different amount on each lap, typically 0.1 seconds and at worst 2.1. Each lap is shifted until it crosses the timing lines when it should.
3. **Pin to official times:** every lap crosses the start, both sector lines and the finish at its official time, so the gaps add up exactly.
4. **Split by speed:** divide the circuit into bands by the average speed of every lap, and add up the gain in each.
5. **Look for repeats:** compare the gains of the same two drivers within a weekend and between weekends.

## How I built it

1. **Join two imperfect feeds.** Speed is smooth, but adding it up into distance slowly drifts. Position does not drift, but each sample is several metres out. Speed gives the shape of the lap and position corrects it.
2. **Draw one line per session.** Every lap is measured along the same line, made from the pooled positions of all of them. That way 2,000 metres means the same place for every driver.
3. **Test before using the answer.** Each lap is first placed with only its start and finish times, which leaves the two sector times free as a check. They are added only after that check.
4. **Start small.** The first version covered 2024 and compared each pair once. The 2023 and 2025 seasons, and the test for habits, came later.

## Problems I ran into

### The clock was wrong on every lap

The telemetry clock disagreed with official timing by a different amount on each lap, so no single correction could fix it. Each lap now gets its own shift, worked out from when it should have crossed the timing lines.

### The first way of splitting the gap was noise

The plan was to split the gap into braking, cornering and full throttle. When I tested it on simulated copies of real laps, the split had an error of 0.29 seconds, larger than the typical gap itself. A clock error of a few hundredths of a second moves time from the exit of a corner to its entry, which looks like better braking. I changed to speed bands. A band is entered and left at the same speed, so most of that error cancels, and the error fell to 0.05 seconds.

### Some laps were frozen

On a few laps the speed feed sticks on one value while the car keeps moving. I first saw it when choosing a lap for the homepage: the 2026 pole lap at Suzuka was frozen for 26 seconds. The code now rejects any lap with no change in speed for more than four seconds.

### Three seasons were too slow to download

Each lap needs two requests, and the source allows 30 a minute, so 2,400 laps one at a time would take well over two hours. Most quick laps are set in the last minutes of each session, so the script now asks for every car at once in windows of up to eight minutes and splits them up afterwards. A season takes about 15 minutes.

## How far can it be trusted?

- **Where the car is:** placed using only the start and finish times, laps crossed the two sector lines within about 0.022 seconds of when they should have. The sector times were then added, so the final laps should be closer still.
- **Gain per speed band:** re-measuring simulated copies of each pair of laps gave a typical error of 0.05 seconds per band. The typical gap between teammates is 0.21 seconds, so one pair is a rough guide and three seasons are much firmer.
- **Known laps:** the tests build laps whose true time is known at every point, and check that the method recovers them.

## Limits

- **Four samples a second:** at 300 km/h the car moves about 20 metres between samples, so braking points cannot be compared.
- **Sharp spikes in the gap:** brief jumps of up to about 0.1 seconds in the middle of a corner are often sampling error. The level between corners is more reliable.
- **Gains carry over:** a better corner exit also shows up as time gained on the straight after it.
- **Mistakes:** pairs more than 2% apart are left out, because one of them was probably not a clean lap.
- **Two changing parts:** comparing teammates shows how they differ from each other, not from everyone else.
- **Missing sessions:** seven were wet or partly wet, and two have no lap times in OpenF1 (Imola 2023, which was cancelled, and Baku 2025). Laps where the speed feed froze are left out.

## Next steps

Find out why drivers repeat themselves within a weekend but not between them, by grouping circuits with similar corners.

## Reproduce it

Install the repo as described in the [main README](../../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads about 2,400 laps, which takes around 45 minutes within OpenF1's free limit. Later runs take about three minutes. Use `--example Suzuka 2025` to draw another session. Every pair is in [`results/gaps.csv`](results/gaps.csv), and the method is in [`src/racelab/telemetry.py`](../../../src/racelab/telemetry.py) and [`src/racelab/habits.py`](../../../src/racelab/habits.py).
