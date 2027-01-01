# Comparing laps

**Question:** where does one lap beat another, and does it happen again?

**Answer:** for two laps, a tool finds the three corners that cost the slower one most. On F1 laps it names the costliest corner correctly 82% of the time. Over three seasons, teammates found 67% of the gap between them below 220 km/h, but only about 4% of where a driver gains repeats from one weekend to the next.

![Speed, time lost, throttle and brake for two laps at Miami, with the three costliest corners shaded](../../docs/assets/lap-comparison.png)

[Compare two laps](../../docs/lap-comparison/index.html) from F1 qualifying, or load your own from iRacing.

## Why it matters

Laying two laps over each other is a basic tool of race engineering. Speed shows where two laps differ, the pedals show what the drivers did there, and the running time difference shows whether it mattered. The danger is reading too much into it, so I also measured how often such a difference comes back.

## Results

One pair of laps can surprise you. At Miami in 2026 the gap at the line was 0.166 seconds, but Verstappen was nearly 0.4 behind before the middle of the lap and then won more than half of it back.

Over three seasons, low speed is what separates teammates. They spend 44% of the lap below 220 km/h and find 67% of the gap there. It is hardly ever a habit, though: about 66% of the detail in one comparison will not be there next time.

So use the tool to see what happened on two laps, and not to judge a driver.

## Where did this lap lose time?

The tool works with any two drivers in 46 F1 qualifying sessions, and with laps exported from the iRacing simulator, which are read in your browser and never uploaded. It shows speed, time lost, throttle and brake by distance, marks the three costliest corners and says what differed there.

Each corner runs from its braking zone to the next one, so it includes the straight that follows. A slow exit costs time all the way down that straight, and this counts it against the corner that caused it. The losses add up exactly to the gap between the laps.

How far it can be trusted:

| Test on F1 laps | Result |
|---|---|
| Named the costliest corner | 82% of the time |
| Named one of the true three costliest | 97% of the time |
| Same, when the corner cost over 0.2 s | right 91% of the time |
| Same, when it cost 0.05 to 0.1 s | right 69% of the time |
| Error in the time lost at one corner | 0.021 s in the middle session |
| Gap at a sector line that was held back | 0.029 s out |

The first five rows treat 475 pairs of real laps as the truth, add realistic timing noise and compare them again. The last uses only real data: the gap at one official sector line was hidden and then predicted, 950 times. The page shows the likely error for each session, and warns about badly recorded laps.

[Full notes and code](two-laps).

## Where do teammates differ?

Teammates drive the same type of car, so where one gains on the other says something about driving. I compared them 1,151 times, over 62 dry qualifying sessions from 2023 to 2025.

![Share of the gap between teammates and of lap time in four speed bands](../../docs/assets/qualifying-telemetry-season.png "Where blue is longer than grey, teammates differ more than the time spent there would explain.")

| Part of the lap | Share of lap time | Share of the gap | 95% interval |
|---|---|---|---|
| Under 150 km/h | 21% | 31% | 27% to 35% |
| 150 to 220 km/h | 23% | 36% | 33% to 39% |
| 220 to 280 km/h | 30% | 24% | 22% to 26% |
| Over 280 km/h | 26% | 9% | 7% to 12% |

The share below 220 km/h was 71% in 2023, 70% in 2024 and 60% in 2025.

Between the front two on the grid, who often drive different cars, 21% of the gap was above 280 km/h. That fits cars differing in power and drag, but the interval runs from 10% to 34%, so it is only a hint.

![Speed, running gap and circuit map for Norris and Piastri at Monza in 2024](../../docs/assets/qualifying-telemetry.png "In the lower graph, Norris is ahead above zero and Piastri is ahead below it. The map shows where each of them gained.")

At Monza in 2024, 0.109 seconds separated the front two. Piastri was ahead for much of the lap, and Norris won pole in the last two corners.

## Is it a habit?

A gain that a driver makes at every circuit is a habit. One that shows up in Q1 and Q3 of the same weekend, but not at the next race, belongs to that circuit or set-up. One that never repeats is a mistake, a gust of wind or a measuring error.

![How much of the differences between teammates repeats, and the two strengths that held up across weekends](../../docs/assets/qualifying-telemetry-habits.png "Two thirds of what separates teammates belongs to one lap only. The small dark bar is the part that repeats every weekend.")

| How often it repeats | Share of the differences |
|---|---|
| On one lap only | 66%, of which measuring error is about 24 points |
| Within one weekend, between Q1 and Q3 | 30% |
| Every weekend | 4% (2% to 8%) |

Of 80 possible strengths checked, across 20 pairs of teammates, two were clear enough not to be luck. Both were Hamilton gaining on Russell at high speed, by about 0.05 seconds a lap in each band. The telemetry cannot say whether that was driving or a set-up with less wing.

[Full notes and code](qualifying).

## Method

1. Measure distance. The public feed samples about four times a second. Adding up speed gives the shape of the lap, and position samples stop it drifting. All laps of a session share one reference line.
2. Fix the clock. It disagrees with official timing by a different amount on each lap, typically 0.1 seconds and at worst 2.1. Each lap is shifted until it crosses the timing lines when it should.
3. Pin to official times at the start, both sector lines and the finish, so the gaps add up exactly.
4. Split the gap: by corner in the tool, and by speed over the seasons.
5. Look for repeats, within a weekend and between weekends.

iRacing files hold 60 samples a second but no clock, so time comes from counting samples.

## How I built it

The study of whole seasons came first. I wrote the clean-up in Python for 2024, then added 2023, 2025 and the test for habits. I rewrote it in JavaScript so that visitors can pick any two drivers without a server, and the two versions agree to within 0.003 seconds on well-recorded laps.

The gap is split at braking points, which counts a slow exit against the corner that caused it. As a check, each lap is first placed with only its start and finish times, which leaves the sector times free. Laps crossed the sector lines within about 0.022 seconds of when they should have.

## Problems I ran into

### The first way of splitting the gap was noise

The plan was to split the gap into braking, cornering and full throttle. On simulated copies of real laps, that had an error of 0.29 seconds, larger than the typical gap itself. A tiny clock error moves time from the exit of a corner to its entry. I changed to speed bands, which are entered and left at the same speed, and the error fell to 0.05 seconds.

### There was no right answer to check against

Nobody publishes which corner really cost the most time. I tested the tool in two ways: adding noise to real laps, and hiding an official sector time. Both gave a similar error, which is why I trust the figure.

### Some laps were frozen or badly recorded

On a few laps the speed feed sticks while the car keeps moving. The 2026 pole lap at Suzuka was frozen for 26 seconds. The code now rejects any lap with no change in speed for more than four seconds. At Shanghai and Spielberg in 2026, some laps disagreed with official timing by more than 0.15 seconds. The page tries an earlier part of qualifying first, and warns if nothing is good enough.

### Three seasons were too slow to download

One lap at a time, 2,400 laps would take well over two hours. The script now asks for every car at once in windows of up to eight minutes and splits them up afterwards.

### One word stopped a whole session

Singapore in 2026 would not load. The source had put the letters "RT" where a finishing position should be. Anything that is not a number now counts as no position.

## Limits

- F1 samples are up to 20 metres apart, and the brake is only on or off, so braking points are not compared.
- It shows what differed, not why. My [own driving](../18-my-own-driving) project goes further, using many laps.
- Different conditions make a comparison less fair. Fuel, tyres and track temperature change between laps, so simulator laps should come from one session.
- Teammates only differ from each other, not from everyone else. Pairs more than 2% apart are left out.
- Some circuits are harder. The error at one corner was about 0.06 seconds at Monaco, and at Interlagos in 2025.
- Missing sessions: seven were wet or partly wet, and OpenF1 has no lap times for Baku in 2025.

## Next steps

- Add official corner numbers and names, so a loss reads as "turn 11" rather than a distance.
- Find out why drivers repeat themselves within a weekend but not between them, by grouping circuits with similar corners.

## Sources

- [OpenF1](https://openf1.org/docs): timing, tyres and car data, sampled about 3.7 times a second, from 2023 on.
- [iRacing](https://www.iracing.com): laps are exported by the visitor and read in the browser.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python qualifying/run.py    # about 45 minutes the first time
python two-laps/run.py      # about 40 minutes the first time
node two-laps/check.mjs     # tests the tool, about a minute
```

The method is in [`src/racelab/telemetry.py`](../../src/racelab/telemetry.py) and [`src/racelab/habits.py`](../../src/racelab/habits.py), and the tool's version in [`docs/lap-comparison/`](../../docs/lap-comparison/openf1.js).
