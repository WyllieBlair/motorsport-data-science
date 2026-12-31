# Pit wall dashboard

_The full notes for one part of [Race strategy control room](../README.md)._

**Question:** what would a strategist need to see, lap by lap, in a replayed race?

**Answer:** mostly one thing: where the car comes out if it stops now. The dashboard forecasts that for any driver on any lap of a 2025 or 2026 race. On 896 real stops it was 1.02 places out on average, and within one place 81% of the time.

![The dashboard on lap 18 of the 2025 Japanese Grand Prix](../../../docs/assets/pit-wall.png)

[Try the live version](../../../docs/pit-wall/index.html).

## Why it matters

A strategist has seconds to decide whether to stop. The question is rarely how long a stop takes, but which cars it will put the driver behind.

## What it shows

- **After a stop:** the expected place, a likely range, and the gaps to the cars in front and behind.
- **Cost of a stop:** measured from this race once three cars have stopped, and from earlier races before that.
- **If a safety car came out now:** where the same stop would put them, when it is cheaper and many rivals stop too.
- **Penalties:** a time penalty counts in the cost and the undercut from the moment it is announced.
- **Traffic:** a warning if a car on another lap would be just in front on the road.
- **Undercut:** the chance of passing the car ahead by stopping first, and the risk from the car behind, before anyone knows when the rival will answer. Both come from the [undercut analysis](../undercut).
- **Tyres and pace:** tyre age against when teams usually stop, and recent pace against the car ahead.
- **Safety car chance:** the average over the next five laps.

Everything on the screen uses only laps finished by that point. A test changes the rest of the race and checks that the screen stays the same.

## How good are the forecasts?

Settings were learned from 2023 and 2024. The test covers every stop in 2025 and 2026 that could be measured, comparing the forecast from the lap before with the place after the out lap. For a safety car, the forecast is told that it came out on the lap of the stop, as a team would know.

| Stops | Number | Forecast, places out | Usual drop, places out | Within one place | In the 80% range |
|---|---|---|---|---|---|
| Green flag, 2025 | 505 | 1.12 | 2.55 | 78% | 80% |
| Green flag, 2026 | 391 | 0.88 | 1.78 | 84% | 83% |
| Green flag, a lap or more down | 90 | 0.52 | 1.21 | 94% | 88% |
| Safety car | 99 | 1.41 | 1.97 | 66% | 70% |
| Virtual safety car | 99 | 1.03 | 2.04 | 78% | 84% |

"Usual drop" assumes that every stop costs the typical number of places in 2023 and 2024: four under green, one if already lapped, two under a safety car and three under a virtual one.

- **Rivals who stop too:** under green, assuming that nobody else stops was 1.10 places out. Under a safety car it was 1.62, and under a virtual one 1.65.
- **The version before this one** ignored lapped cars and penalties. It was 1.04 places out on green flag stops, when this version was 0.99. Both figures predate the correction to the stop records, described under [Problems I ran into](#problems-i-ran-into). It also could not forecast most safety car stops.
- **Traffic:** stops that came out just behind a car on another lap cost about 1.5 seconds more than others in 2023 and 2024, and 1.3 in the later seasons. The dashboard says so, but does not add it to the forecast.

The changes were developed on 2023 and 2024. The later seasons had been used to test the first version, so this is not a fully independent test.

## Method

1. **Load:** your browser fetches laps, stints, pit stops and race control messages from [OpenF1](https://openf1.org). Nothing is stored on this site.
2. **Rebuild the order:** line crossing times give the order and gaps after each lap.
3. **Cost a stop:** the in lap and out lap, against cars that stayed out on the same laps.
4. **Allow for rivals:** each has a chance of stopping on the same lap, learned from tyre age, stops made and how close they are. Under a safety car, one average did better: 54% stop, or 36% under a virtual one.
5. **Forecast:** add the cost to the car's gap, and count the cars likely to be in front.

The browser and the test run the same code, in [`docs/pit-wall/engine.js`](../../../docs/pit-wall/engine.js).

## How I built it

1. **Decide on one number.** A timing screen shows everything. I started from the decision instead, and put the place after a stop first.
2. **Same code twice.** The forecasts are written once in JavaScript. The page runs them in the browser and the test runs them in Node, so the version I tested is the version you see.
3. **No server.** The page fetches each race straight from OpenF1. Nothing is republished and there is nothing to keep running.
4. **Learn from the race itself.** The cost of a stop starts from past races, then switches to this race once three cars have stopped.
5. **Guard against hindsight.** It is easy to let a replay peek at the future. A test rewrites the rest of the race and checks that the screen does not change.

## Problems I ran into

### It assumed nobody else would stop

The first version moved one car and held the rest still. When rivals stopped on the same lap, the real place was 1.3 better than forecast on average. Each rival now has its own chance of stopping, learned from 2023 and 2024.

### It was worse than a guess under a virtual safety car

On the first 13 of those stops the forecast was 1.69 places out, and simply assuming the usual drop was 1.38. The forecast did not know that the caution was out, or that others would react to it. I told it both, and measured the cost of a stop against nearby cars that stayed out instead of the whole field. It now covers 99 such stops and is 1.03 places out, against 2.04.

### Lapped cars were read too early

A car a lap down finishes its lap after the leader has started another. The test read its place before it had come round, and fixing that changed the result of 55 of 907 stops. The place is now read once that car has finished its own out lap.

### Stops that were not stops

OpenF1 records a trip through the pit lane as a stop even when the car keeps its tyres. In Montreal in 2025 and Baku in 2026, the whole field was sent through behind a safety car. Leaving those trips out moved the average green flag error from 0.99 to 1.02 places. It is a slightly worse score, and the right one. The dashboard also now recognises 2026 red flags, which OpenF1 words differently.

### The forecasts became unreadable

A redesign of the homepage turned the forecasts into dark text on teal, because both pages used the same style name. I renamed it, and a test now fails if an interactive page reuses a homepage style.

## Limits

- **Safety cars are still the weak spot.** Teams tend to stop together or not at all, and the model treats each one separately.
- **The safety car chance is one average** for every circuit and every lap after the first. The [safety car project](../../08-safety-car-probability) found that a circuit's own record predicts worse.
- **It replays past races.** It needs OpenF1 to be up, and OpenF1 closes free access while an F1 session is running.

## Next steps

- **Done:** rivals stopping under a safety car, lapped cars, time penalties, and a safety car chance that leaves out lap 1.
- **Needs people:** the plan was to time users answering strategy questions with this screen and with a timing page. That takes real volunteers, so it has not been done, and nothing here shows that the screen helps anyone decide.
- **Not possible for free:** live races. OpenF1 closes free access while a session is running.

## Reproduce it

Install the repo as described in the [main README](../../../README.md). You also need [Node](https://nodejs.org) 22 or later. From this folder:

```bash
python fetch.py
node run.mjs
```

The download takes about 20 minutes the first time. Every tested stop is in [`results/stops.csv`](results/stops.csv).
