# Race pace report

_The full notes for one part of [Tyres and race pace](../README.md)._

**Question:** who was really quickest once pit laps, safety cars and outliers are removed?

**Answer:** the winner, in about six races out of ten. Across 74 dry races from 2023 to 2026, the winner had the quickest underlying pace in 44. Most races were too close to call: the winner was clearly quickest in 11, and clearly beaten on pace in five.

![The winner's pace against the quickest other driver in 74 races from 2023 to 2026](../../../docs/assets/race-pace.png)

## Why it matters

Winning can come from strategy, a good start or a rival's bad luck. Teams want to know how fast each car really was, because that says more about the next race.

## Results

How often the winner was also the quickest driver, on three measures of pace:

| Season | Races | All laps | Clean laps | Adjusted | Clearly quickest | Clearly beaten |
|---|---|---|---|---|---|---|
| 2023 | 17 | 14 | 12 | 15 | 4 | 1 |
| 2024 | 19 | 13 | 10 | 7 | 3 | 1 |
| 2025 | 20 | 19 | 9 | 12 | 1 | 1 |
| 2026 | 18 | 16 | 12 | 10 | 3 | 2 |
| **All** | **74** | **62** | **43** | **44** | **11** | **5** |

- **All laps** is the average of the whole race, pit stops and safety cars included. It mostly repeats the result.
- **Clean laps** is the median once pit laps, safety cars and outliers are gone. It still favours drivers on newer tyres or with less fuel.
- **Adjusted** also allows for tyre compound, tyre age, fuel and traffic. The charts and the last two columns use this one.

The seasons differ. In 2023 Verstappen was quickest in 15 of the 17 races. In 2024 the winner was quickest in only seven of 19.

The five winners who were clearly not the quickest:

| Race | Winner | Quicker driver | Gap per lap |
|---|---|---|---|
| 2023 Lusail | VER | NOR | 0.62 s |
| 2024 Spielberg | RUS | VER | 0.35 s |
| 2025 Lusail | VER | PIA | 0.37 s |
| 2026 Madring | ANT | NOR | 0.39 s |
| 2026 Las Vegas | VER | PIA | 0.37 s |

## The latest season, race by race

![The winner's pace against the quickest other driver in each measured race of 2026](../../../docs/assets/race-pace-latest.png)

The same figures for every race since 2023 are in [`results/races.csv`](results/races.csv).

## Across each season

![The ten quickest drivers of each season by average gap to the quickest driver](../../../docs/assets/race-pace-season.png)

The driver with the best average pace was Verstappen in 2023, Norris in 2024 and 2025, and Antonelli in 2026. Norris and Piastri were almost level in 2025, at 0.12% and 0.13% of a lap behind the quickest. On a 90-second lap, 0.1% is about 0.09 seconds. Drivers measured in under three quarters of a season's races are left out.

## Method

1. **Choose races.** Of the 93 races held from 2023 to 2026, 19 are left out. Eight were wet. In ten, tyre degradation cannot be told apart from fuel burn, usually because everyone stopped at about the same time. In one, Miami 2025, almost half the laps are missing from the data.
2. **Clean:** use the rules from the [tyre degradation model](../tyre-wear), which drop first laps, pit laps, laps not run under green and laps over 3% slower than the driver's median. This keeps 68,244 of 84,049 laps. A driver needs 15 clean laps to be ranked.
3. **Adjust:** the tyre model gives each driver a pace level, comparing them on the same tyre, tyre age and race lap, and in clear air.
4. **Measure the doubt:** refit the model 1,000 times on resampled ten-lap blocks. A gap is called clear when its 95% interval does not include zero.

## Does the adjustment help?

A fair measure of pace should give similar gaps in both halves of a race. For each driver, the adjustment was learned from the other drivers only.

| Season | Clean laps | Adjusted | Races where adjusted was steadier |
|---|---|---|---|
| 2023 | 0.34 s | 0.27 s | 13 of 17 |
| 2024 | 0.40 s | 0.24 s | 19 of 19 |
| 2025 | 0.36 s | 0.26 s | 17 of 20 |
| 2026 | 0.37 s | 0.31 s | 14 of 18 |

The times are the average change in a driver's gap between halves. The method was built on 2024 and then used unchanged on the other seasons, where it still helped, but by less. The tests also simulate a race with known driver pace and check that the model recovers it.

## How I built it

1. **Reuse before writing.** The lap cleaning and the regression come from the tyre project, so both projects agree on what a representative lap is.
2. **Three measures, not one.** I kept the two simpler measures beside the adjusted one, to show how much each step changes the answer.
3. **Build on one season.** The method was developed on 2024, then run unchanged on 2023, 2025 and 2026. That shows whether it only worked on the races it was built with.
4. **Resample in blocks of ten laps.** Neighbouring laps are alike, so drawing single laps at random would have made the results look more certain than they are.
5. **Test on made-up races,** where each driver's true pace is known.

## Problems I ran into

### Some races cannot be measured at all

When everyone stops at about the same time, tyre age and fuel load rise and fall together, and the model cannot tell them apart. It still gives an answer, which is worse than giving none. I added a check on how much of the lap number is left once the other terms are known, and left out races below a cut-off. In 2024 that removed Jeddah and Lusail. The cut-off was set after seeing how the races compared, so the closest calls are listed under Limits.

### Missing laps made slow drivers look quick

The simplest measure, an average of every lap, went wrong in three ways:

- A slow lap that was never recorded flattered that driver, so a lap missing for one driver is now left out for everyone.
- Under a red flag, some drivers' lap times include the wait and others' do not, so those laps are dropped too.
- Drivers who retired early missed the slow laps behind later safety cars, so they get no average.

Each has a test now.

### The race list was not reliable

Going from one season to four brought in cancelled races, which the source still lists, and Miami in 2025, where only 55% of the laps exist. The script now checks for both before measuring anything.

## Limits

- **Pace shown, not pace available:** a leader with a safe gap slows down to save tyres, so winners can look slower than they could have gone.
- **Driver and car together:** this does not separate the two. The [driver versus car project](../../05-driver-vs-car) does.
- **Traffic is roughly measured:** only a gap under 1.5 seconds at the finish line counts, so being held up elsewhere is missed. This matters most in Monte Carlo.
- **Intervals are approximate:** each driver has only a few stints, and the rival is picked for being quickest, which slightly favours the rival.
- **With 74 races, a few clear gaps will be chance.** A 95% interval can miss the truth, so read the clear cases as strong hints.
- **Some races only just made the cut** for telling fuel from tyre degradation. Monza and Monte Carlo in 2026 are the closest calls among those kept, and Kuala Lumpur 2026 and Jeddah 2023 among those left out.
- **Gaps in the data:** laps with a missing time, or halted by a red flag, are left out of the all-laps average for everyone. Drivers who retired before 90% of the distance have no all-laps average.

## Next steps

- **Earlier seasons cannot be added.** This needs each lap's tyre, pit and flag records, and OpenF1 starts in 2023.
- **Measure traffic all the way round the lap**, from the cars' positions on track, instead of only at the finish line.
- **Split the pace into driver and car.** The [driver versus car project](../../05-driver-vs-car) uses a simpler measure of pace, which agrees closely with this one. Using these levels instead would also allow for tyres and traffic.

## Reproduce it

Install the repo as described in the [main README](../../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads four seasons, which takes about 20 minutes because OpenF1 limits how fast data can be fetched. Use `--years 2026` for one season. Every driver's pace in every race is in [`results/pace.csv`](results/pace.csv), and the measures are in [`src/racelab/pace.py`](../../../src/racelab/pace.py).
