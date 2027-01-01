# Tyre degradation model

_The full notes for one part of [Tyres and race pace](../README.md)._

**Question:** how much time does each compound lose per lap, once fuel burn is separated out?

**Answer:** about 0.05 to 0.06 seconds per lap on average across 74 dry races from 2023 to 2026. The circuit matters far more than the compound: average degradation ran from 0.02 seconds a lap in Montreal to 0.12 at Sakhir.

![Seconds lost per lap of tyre age at each circuit](../../../docs/assets/tyre-degradation.png)

[Fit a real race by hand](../../../docs/tyre-fit/index.html).

## Why it matters

New tyres are faster, but a stop to fit them takes about 20 seconds or more. How quickly tyres fade decides when that is worth paying.

## Results

Seconds lost per lap of tyre age, pooled over races:

| Compound | Average | 95% interval | Spread between races | Races |
|---|---|---|---|---|
| Soft | 0.062 | 0.044 to 0.080 | 0.039 | 32 |
| Medium | 0.061 | 0.052 to 0.070 | 0.028 | 72 |
| Hard | 0.052 | 0.044 to 0.059 | 0.025 | 62 |

The spread is the standard deviation of the true degradation rate from race to race. It is about half the average, so one race says little about the next.

**Do softer tyres degrade faster?** Comparing compounds within the same race removes the effect of the circuit:

| Comparison | Extra degradation per lap | 95% interval | Races |
|---|---|---|---|
| Medium minus hard | 0.013 | 0.007 to 0.020 | 60 |
| Soft minus medium | 0.002 | -0.007 to 0.011 | 30 |
| Soft minus hard | 0.007 | -0.006 to 0.019 | 20 |

Mediums degraded faster than hards. For softs the data cannot say, perhaps because teams choose softs mainly where degradation is low and look after them.

**Does it predict?** Average error for the later laps of stints by unseen drivers, over the 74 races:

| Method | Error (seconds) |
|---|---|
| Model | 0.521 |
| One shared trend | 0.544 |
| No change | 0.676 |

The model beat the shared trend in 54 races, by 0.023 seconds on average (95% interval 0.013 to 0.034). With only three races this was too close to call. The gain is real but small.

**Does last year help?** Barely. Average miss when predicting a race's degradation from earlier seasons, over 49 races:

| Prediction | Miss (seconds per lap) |
|---|---|
| Earlier races at the same circuit | 0.026 |
| Average of all circuits | 0.028 |
| Mix of the two | 0.025 |

The gaps between them could all be chance.

**Do tyres degrade faster on a hot track?** Not clearly. Comparing races at the same circuit, a track 10 degrees hotter added 0.010 seconds a lap, but the 95% interval runs from -0.004 to 0.023. Teams can also choose to push less when it is hot, which would hide some of the effect.

**Is there a sudden drop before a stop?**

![Seconds slower than the trend over the last five laps of a stint](../../../docs/assets/tyre-late-drop.png)

Lap times do fall away from the steady trend, by 0.24 seconds on the last lap before the in lap. But stints that ran on, usually to the flag, show nearly the same: 0.20 seconds. So this is probably not a cliff that forces teams to stop. More likely, degradation speeds up slightly late in any stint, or drivers ease off.

## The car dynamics: why do tyres degrade faster at some circuits?

A tyre wears where it slides, and it slides more the closer it is to its limit. So a lap with long, fast corners should cost more rubber than one with slow corners and straights. The [car dynamics project](../../09-what-makes-a-lap-fast/car-dynamics) works out the forces on a real pole lap, which gives a score for how hard each circuit works the tyres.

![Measured tyre degradation against the work done by the tyres on one lap, at 11 circuits](../../../docs/assets/tyre-work.png)

Circuits that work the tyres harder do tend to have faster degradation, with a rank correlation of 0.65 across 11 circuits. Predicting each circuit from the other ten, tyre work missed by 0.018 seconds a lap on average, against 0.027 for simply using their average.

Sakhir is the clear exception: its tyres degrade twice as fast as its corners suggest. Its [rough, granite-based asphalt](https://press.pirelli.com/pirelli-bahrain-grand-prix-preview/) is a likely reason, because this score knows nothing about the asphalt. Eleven circuits is a small sample, so treat this as a good lead and not a law.

## Did the new 2026 cars change degradation?

Not clearly. Degradation in 2026 was 0.012 seconds a lap lower than in earlier seasons at the same circuits, but the interval includes no change.

## Why it is hard

Cars get faster as fuel burns off and slower as tyres degrade, and both happen every lap. Within one stint the two cannot be told apart. Drivers stop on different laps, though, so tyres of different ages run on the same lap. The model uses that overlap.

## Method

1. **Clean:** drop the first lap, pit laps, laps not run under green, wet tyres and laps over 3% slower than the driver's median. Keep stints with at least 8 clean laps, and compounds with at least 4 stints.
2. **Fit:** one regression per race, with a pace level for each driver and compound, a shared effect per race lap (fuel and track evolution), a traffic effect and a degradation rate for each compound. Standard errors are clustered by driver.
3. **Validate:** hold out whole drivers. The first 5 laps of each stint set its pace, then the model predicts the rest. It is compared with assuming no change and with one shared trend.
4. **Pool:** average the races with a random-effects model, which gives precise races more weight and allows degradation to differ between races.

The tests simulate races with known degradation rates and check that the model recovers them.

## How I built it

1. **Simulated races first.** I wrote the model and tested it on made-up races with known degradation before touching real data. If it could not find an answer I had put there, a real result would mean nothing.
2. **Then three real races,** at Sakhir, Catalunya and the Hungaroring in 2024, and then all 74.
3. **Hold out whole drivers.** Holding out random laps would have been too easy, because the model would already know that driver's pace.
4. **Average with care.** Races differ for real, not only by luck. The pooled average allows for that, so its range is wider than a plain average would give.
5. **Share the code.** The model sits in the shared package, and the race pace, simulator and car dynamics projects all use it.

## Problems I ran into

### The first data source closed

The project was planned around Formula 1's own live timing archive, read with a popular Python library. By the time I needed real races, the archive asked for a login. I moved to OpenF1, which is free and open, and wrote a small reader that saves every answer, so nothing is downloaded twice. Every later F1 project uses that reader.

### Three races proved almost nothing

On the first three races the full model barely beat one shared trend. At Sakhir the errors were 0.337 and 0.342 seconds. With so few races, I could not tell a real gain from luck. Pooling 74 races settled it: the model is better by 0.023 seconds, and the range excludes zero.

### Stints that never happened

The source starts a new stint whenever a car drives through the pit lane, even if it keeps its tyres. When a whole field was sent through behind a safety car, every car seemed to fit new ones. Tyre age gives it away, because it carries on counting. Stints are now joined unless the tyres really changed. I reran everything, and only the last digits moved.

## Limits

- 19 of the 93 races with timing were left out: 8 were wet, and in 11 nearly everyone stopped together, so fuel and degradation could not be separated. OpenF1 has no timing for Imola 2023, or for Sakhir and Jeddah 2026.
- Soft, medium and hard are relative names. Pirelli brings a different set to each circuit, so a hard at one race can be the medium at another. OpenF1 does not record which set was used, so I cannot compare the actual compounds.
- Two races gave negative degradation (Las Vegas and Montreal in 2026). Tyres rarely get quicker with age, so something else, such as a drying or cooling track, is probably mixed in.
- Most circuits have only two to four races, so their order in the figure is uncertain.
- Fuel loads are not public. Lap number stands in for fuel, so it also absorbs track evolution.
- Drivers manage their pace, so this measures the degradation seen in lap times, not the tyre's physical limit.
- Degradation is treated as linear, so the slight slowing at the end of stints is missed.
- Teams stop when tyres fade, so the worst laps are often never seen.
- The validation gives the model each later lap's real traffic, which a strategist would not know in advance.
- Traffic is judged only from the gap at the finish line, and misses lapped cars.

## Reproduce it

Install the repo as described in the [main README](../../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads 93 races, which takes about ten minutes. After that it takes under a minute. Full tables are in [`results`](results).

The model is in [`src/racelab/tyres.py`](../../../src/racelab/tyres.py), so later projects can reuse it.
