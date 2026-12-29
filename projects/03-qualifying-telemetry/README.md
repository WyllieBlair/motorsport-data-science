# Qualifying telemetry comparison

**Question:** where on the lap does one driver gain time on another?

**Answer:** mostly at low speed. Across 21 dry qualifying sessions in 2024, the quicker of two teammates found 67% of the gap below 220 km/h, where only 45% of the lap time is spent. Above 280 km/h, with the same car, there is little to gain.

![Speed, running gap and circuit map for Norris and Piastri at Monza in 2024](../../docs/assets/qualifying-telemetry.png)

At Monza, 0.109 seconds separated the front two. Norris did not lead all the way: Piastri was ahead for much of the lap, and Norris won pole in the last two corners.

## Why it matters

Teammates drive the same type of car, so where one gains on the other says something about driving. It also shows a driver where the time is.

## Results

![Share of the gap between teammates and of lap time in four speed bands](../../docs/assets/qualifying-telemetry-season.png)

204 pairs of laps by teammates, each from the last part of qualifying that both drivers reached.

| Part of the lap | Share of lap time | Share of the gap | 95% interval |
|---|---|---|---|
| Under 150 km/h | 22% | 31% | 25% to 38% |
| 150 to 220 km/h | 24% | 36% | 32% to 40% |
| 220 to 280 km/h | 30% | 26% | 21% to 31% |
| Over 280 km/h | 25% | 7% | 4% to 11% |

Between the front two on the grid, who often drive different cars, 32% of the gap was above 280 km/h. That fits cars differing in power and drag, but with 21 pairs the interval runs from 1% to 62%, so it is only a hint.

## Method

1. **Measure distance:** add up speed over time to get the shape of the lap, and use position samples to stop it drifting. All laps of a session share one reference line, made from their pooled positions.
2. **Fix the clock:** the telemetry clock disagrees with official timing by a different amount on each lap, typically 0.1 seconds and at worst 1.3. Each lap is shifted until it crosses the timing lines when it should.
3. **Pin to official times:** every lap crosses the start, both sector lines and the finish at its official time, so the gaps add up exactly.
4. **Split by speed:** divide the circuit into bands by the average speed of every lap, and add up the gain in each.

## How far can it be trusted?

- **Where the car is:** placed using only the start and finish times, laps crossed the two sector lines within about 0.022 seconds of when they should have. The sector times were then added, so the final laps should be closer still.
- **Gain per speed band:** re-measuring simulated copies of each pair of laps gave a typical error of 0.06 seconds per band. The typical gap between teammates is 0.29 seconds, so one pair is a rough guide and the season is much firmer.
- **Known laps:** the tests build laps whose true time is known at every point, and check that the method recovers them.

## A plan that did not work

The first plan was to split the gap into braking, cornering and full throttle. That split had an error of 0.25 seconds, nearly as large as the gap itself. A clock error of a few hundredths of a second moves time from the exit of a corner to its entry, which looks like better braking. A speed band is entered and left at the same speed, so most of that error cancels.

## Limits

- **Four samples a second:** at 300 km/h the car moves about 20 metres between samples, so braking points cannot be compared.
- **Sharp spikes in the gap:** brief jumps of up to about 0.1 seconds in the middle of a corner are often sampling error. The level between corners is more reliable.
- **Gains carry over:** a better corner exit also shows up as time gained on the straight after it.
- **One lap each:** a mistake on one lap counts as a difference between drivers. Pairs more than 2% apart are left out.
- **Wet sessions:** Silverstone, Spa-Francorchamps and Interlagos are left out.

## Next steps

Use several laps per driver to separate habits from one-off mistakes, and add 2023 and 2025.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads about 420 laps, which takes around 20 minutes within OpenF1's free limit. Later runs take under a minute. Use `--example` to draw another circuit. Every pair is in [`results/gaps.csv`](results/gaps.csv), and the method is in [`src/racelab/telemetry.py`](../../src/racelab/telemetry.py).
