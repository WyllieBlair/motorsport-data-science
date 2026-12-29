# Pit wall dashboard

**Question:** what would a strategist need to see, lap by lap, in a replayed race?

**Answer:** mostly one thing: where the car comes out if it stops now. The dashboard forecasts that for any driver on any lap of a 2025 or 2026 race. On 912 real stops it was 1.05 places out on average, and within one place 76% of the time.

![The dashboard on lap 18 of the 2025 Japanese Grand Prix](../../docs/assets/pit-wall.png)

The live version is in [`docs/pit-wall`](../../docs/pit-wall/index.html).

## What it shows

- **After a stop:** the place, and the gaps to the cars in front and behind.
- **Cost of a stop:** measured from this race once three cars have stopped, and from earlier races before that.
- **Undercut:** the chance of passing the car ahead by stopping first, and the risk from the car behind. Both come from the [undercut analysis](../06-undercut-analysis).
- **Tyres and pace:** tyre age against when teams usually stop, and recent pace against the car ahead.
- **Safety car:** the average chance over the next five laps.

Everything on the screen uses only laps finished by that point. A test changes the rest of the race and checks that the screen stays the same.

## How good are the forecasts?

Settings were learned from 2023 and 2024. The test covers every stop in 2025 and 2026 that could be measured, comparing the forecast from the lap before with the place after the out lap.

| Stops | Number | Forecast, places out | Usual drop, places out | Within one place |
|---|---|---|---|---|
| Green flag, 2025 | 510 | 1.17 | 2.53 | 74% |
| Green flag, 2026 | 402 | 0.90 | 1.95 | 78% |
| Safety car | 11 | 0.36 | 2.64 | 91% |
| Virtual safety car | 13 | 1.69 | 1.38 | 46% |

"Usual drop" assumes that every stop costs the typical number of places in 2023 and 2024: four under green, and two under a safety car or virtual safety car.

Under a virtual safety car the forecast was worse than the usual drop. The safety car rows are small because most teams stop as soon as it comes out, before the forecast could know about it.

## Method

1. **Load:** your browser fetches laps, stints, pit stops and race control messages from [OpenF1](https://openf1.org). Nothing is stored on this site.
2. **Rebuild the order:** line crossing times give the order and gaps after each lap.
3. **Cost a stop:** the in lap and out lap, against cars that stayed out on the same laps.
4. **Forecast:** add that cost to the car's gap and see where it lands.

The browser and the test run the same code, in [`docs/pit-wall/engine.js`](../../docs/pit-wall/engine.js).

## Limits

- **Only one car stops:** the forecast holds everyone else on track. When rivals stopped on the same lap, the real place was 1.3 better on average. Otherwise it was 0.2 better.
- **Lapped cars are ignored** as traffic, and cars a lap down get no forecast.
- **The safety car chance is one average** for every circuit and lap. The [safety car project](../08-safety-car-probability) found that a circuit's own record predicts worse, but also that lap 1 is far riskier than the rest.
- **It replays past races.** It needs OpenF1 to be up, and OpenF1 closes free access while an F1 session is running.
- **Not tested on people:** the plan was to time users answering strategy questions with this screen and with a timing page. That has not been done.

## Reproduce it

Install the repo as described in the [main README](../../README.md). You also need [Node](https://nodejs.org) 22 or later. From this folder:

```bash
python fetch.py
node run.mjs
```

The download takes about 20 minutes the first time. Every tested stop is in [`results/stops.csv`](results/stops.csv).
