# Lap comparison tool

_The full notes for one part of [Comparing laps](../README.md)._

**Question:** which three corners cost the slower lap the most time?

**Answer:** it depends on the two laps, so this is a tool rather than one result. It lays two laps over each other and marks the three corners where the slower one lost the most. It works with any two drivers in 46 F1 qualifying sessions, and with laps from the iRacing simulator. On F1 laps it named the costliest corner correctly 82% of the time, and picked one of the true top three 97% of the time.

[Compare two laps](../../../docs/lap-comparison/index.html).

![Speed, time lost, throttle and brake for two laps at Miami, with the three costliest corners shaded](../../../docs/assets/lap-comparison.png)

These are the two quickest laps of qualifying at Miami in 2026. The gap at the line was 0.166 seconds, but Verstappen was nearly 0.4 seconds behind before the middle of the lap and then won more than half of it back. The final gap alone hides that.

## Why it matters

This is the first chart a race engineer opens after a session. Speed shows where two laps differ, the pedals show what the drivers did there, and the running time difference shows whether it mattered. A big difference in speed can cost nothing, and a small one before a long straight can cost a lot.

## What it shows

- **Four charts by distance:** speed, time lost so far, throttle and brake. Move along them to read every value at one place on the track.
- **The three costliest corners,** marked on the charts and on a map. Each one opens up close.
- **What differed there:** speed on arrival, at the slowest point and at the end. For simulator laps it adds where braking started, how hard it was, how long ABS worked, and where the throttle was fully open.
- **Every corner in a table,** including those where the slower lap gained.

## Reading the time lost

Each corner runs from its braking zone to the next corner's braking zone, so it includes the straight that follows. A slow exit costs time all the way down that straight, and this counts it against the corner that caused it. The losses add up exactly to the gap between the laps.

Corners are found from the places where both cars slow down by at least 14 km/h. Flat-out bends are not counted, so the numbers can differ from the official ones.

## Method

### F1 laps

1. **Load two laps** from [OpenF1](https://openf1.org), from the last part of qualifying in which both drivers set a time and were recorded well.
2. **Place them on the track.** The public feed samples about four times a second, and its clock is wrong by a different amount on each lap. The method from the [qualifying telemetry project](../qualifying) fixes both, using the car's position and official sector times.
3. **Compare them** every two metres.

The line that laps are measured along was worked out beforehand from every lap compared in that session. Only that line is stored here. The laps load from OpenF1 when the page needs them.

### Simulator laps

Lap files exported from [Garage 61](https://garage61.net) are read inside the browser and never uploaded. They hold 60 samples a second but no clock, so time comes from counting samples. The first and last samples fall just inside the start line, and the time to reach it is added.

## How far can it be trusted?

| Test on F1 laps | Result |
|---|---|
| Named the costliest corner | 82% of the time |
| Named one of the true three costliest | 97% of the time |
| Same, when the corner cost over 0.2 s | right 91% of the time |
| Same, when it cost 0.05 to 0.1 s | right 69% of the time |
| Error in the time lost at one corner | 0.021 s in the middle session |
| Gap at a sector line that was held back | 0.029 s out |

- **The first five rows** treat 475 pairs of real laps as the truth, draw the feed that would have been recorded from each with realistic timing noise, and compare them again, five times each. This cannot show errors that are the same every time.
- **The last row** uses only real data. The gap at one official sector line was hidden and then predicted, 950 times. It agrees with the simulated error.
- **Some circuits are harder.** The error was largest at Monaco, about 0.06 seconds, and at Interlagos in 2025. The page shows the error for each session, and says when a loss is too small to be sure about.
- **Badly recorded laps** get a warning. That was 17 of the 500 pairs, eight of them at Shanghai and Spielberg in 2026.

For simulator laps, tests with made-up laps gave back the lap time within 0.002 seconds and each corner's loss within 0.004.

## How I built it

1. **Move the method into the browser.** The clean-up of F1 laps already existed in Python. I rewrote it in JavaScript so that visitors can pick any two drivers without a server. The two versions agree to within 0.003 seconds on well-recorded laps.
2. **Store only what is slow to make.** The line round each circuit needs every lap of a session, so it is worked out beforehand. The two laps themselves load when you ask for them.
3. **Charge the straight to the corner.** I split the lap at braking points, not at the corners' exits, so that a slow exit counts against the corner that caused it.
4. **Keep simulator files private.** They are read on your own device and never sent anywhere.
5. **Measure the trust.** The page shows its own likely error for each session, because a tool that is sometimes wrong should say when.

## Problems I ran into

### There was no right answer to check against

Nobody publishes which corner really cost the most time, so I could not simply mark the tool's answers. I tested it in two ways. First, I treated real laps as the truth, added realistic timing noise and checked whether the same corner came out. Second, I hid one official sector time and predicted it. Both gave a similar error, which is why I trust the figure.

### Some laps were badly recorded

At Shanghai and Spielberg in 2026, some laps disagreed with official timing by more than 0.15 seconds, more than many corners cost. The page first tries an earlier part of qualifying, where the same drivers may have been recorded better. If nothing is good enough, it shows the laps with a warning.

### Simulator laps came out slightly short

The files start and end just inside the start line, so counting samples missed the last metre or so and the lap time was a little low. Adding the time to reach the line gives the official lap time back within 0.001 seconds, or about 0.02 on a lap that left the track.

### One word stopped a whole session

Singapore in 2026 would not load at all. The source had put the letters "RT" where a finishing position should be, for a car that set no time. The code now reads anything that is not a number as no position.

## Limits

- **F1 brake is only on or off,** and samples are up to 20 metres apart, so the page does not compare F1 braking points.
- **It shows what differed, not why.** An earlier braking point may be a choice or a reaction to something else. The [driving style project](../../18-my-own-driving/driving-style) goes further, using many laps.
- **Two laps are not a habit.** In F1, only about 4% of where one teammate gains on another repeats every weekend.
- **Conditions count.** Fuel, tyres and track temperature change between laps, so simulator laps should come from one session.
- **A missing session:** OpenF1 has no lap times for Baku in 2025.

## Next steps

Add official corner numbers and names to the F1 circuits, so a loss reads as "turn 11" rather than a distance.

## Reproduce it

Install the repo as described in the [main README](../../../README.md), then from this folder:

```bash
python run.py
node check.mjs
```

The first command downloads two seasons of qualifying laps, which takes about 40 minutes within OpenF1's free limit, and saves the line for each session. The second runs the tests above in about a minute, with the same code as the page. Results for each session are in [`results/trust.csv`](results/trust.csv).
