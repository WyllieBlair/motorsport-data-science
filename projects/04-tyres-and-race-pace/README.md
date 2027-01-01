# Tyres and race pace

In 30 of 74 dry races, the winner did not have the best pace.

**In short:** With tyres, fuel and traffic taken out, the winner had the quickest pace in only 44 of 74 dry races from 2023 to 2026, and in the other 30 somebody else did. Tyres lose about 0.05 to 0.06 seconds with every lap they age, and the circuit matters far more than the compound.

![The winner's pace against the quickest other driver in 74 races from 2023 to 2026](../../docs/assets/race-pace.png "Each mark is one race. Left of the line, the winner was the quickest driver. Right of it, somebody else was.")

[Fit a real race by hand](../../docs/tyre-fit/index.html).

## What a lap time hides

A lap time mixes several things together: how quick the car is, how old its tyres are, how much fuel it carries and who is in the way. A team has to pull them apart. How fast tyres fade decides when a stop is worth the 20 to 30 seconds it usually costs, and true pace says more about the next race than the result does.

## Results

One model answers both questions. It measures how lap time changes with tyre age, fuel and traffic, and what is left over is each driver's pace.

Average degradation ran from 0.02 seconds a lap in Montreal to 0.12 at Sakhir. Mediums degraded faster than hards, and for softs the data cannot say.

On pace, the winner was clearly quickest in 11 races and clearly beaten in five. Most were too close to call.

The gap between two drivers should be similar in both halves of a race. After the adjustment it was, more often than before, in every season.

## How fast do tyres degrade?

![Seconds lost per lap of tyre age at each circuit](../../docs/assets/tyre-degradation.png "Further right means tyres that degrade faster. The rings are single races and the large dot is all of them together.")

Degradation is the lap time lost as a tyre ages. Wear is the rubber it loses, which lap times can't show.

Cars get faster as fuel burns off and slower as tyres degrade, and both happen every lap. Within one stint the two cannot be told apart. Drivers stop on different laps, though, so tyres of different ages run on the same lap. The model uses that overlap.

| Compound | Seconds lost per lap | 95% interval | Spread between races | Races |
|---|---|---|---|---|
| Soft | 0.062 | 0.044 to 0.080 | 0.039 | 32 |
| Medium | 0.061 | 0.052 to 0.070 | 0.028 | 72 |
| Hard | 0.052 | 0.044 to 0.059 | 0.025 | 62 |

Comparing compounds within the same race removes the effect of the circuit:

| Comparison | Extra degradation per lap | 95% interval | Races |
|---|---|---|---|
| Medium minus hard | 0.013 | 0.007 to 0.020 | 60 |
| Soft minus medium | 0.002 | -0.007 to 0.011 | 30 |
| Soft minus hard | 0.007 | -0.006 to 0.019 | 20 |

The model predicts drivers it has not seen, but only a little better than one trend shared by every tyre: 0.521 seconds of error a lap against 0.544. Last year's race barely helps to predict this year's. Earlier races at the same circuit missed by 0.026 seconds a lap, and the average of all circuits by 0.028. Tyres did not clearly degrade faster on a hot track, and neither did the new 2026 cars.

**The last laps of a stint.** Lap times do fall away from the trend, by 0.24 seconds on the last lap before the in lap. But stints that ran on, usually to the flag, show nearly the same: 0.20 seconds. So this is probably not a cliff that forces teams to stop.

![Seconds slower than the trend over the last five laps of a stint](../../docs/assets/tyre-late-drop.png "Read it from left to right as the stint runs out. Higher means slower than the tyre's usual trend.")

[Full notes and code](tyre-wear).

## Why do tyres degrade faster at some circuits?

A tyre wears where it slides, and it slides more the closer it is to its limit. So a lap with long, fast corners should cost more rubber. My work on [what makes a lap fast](../09-what-makes-a-lap-fast/README.md#what-holds-the-car-back) gives the forces on a real pole lap, and from them a score for how hard each circuit works the tyres.

![Measured tyre degradation against the work done by the tyres on one lap, at 11 circuits](../../docs/assets/tyre-work.png "Each dot is a circuit. Further right, the tyres work harder. Higher up, they degrade faster.")

Circuits that work the tyres harder do tend to have faster degradation, with a rank correlation of 0.65. Predicting each circuit from the other ten, tyre work missed by 0.018 seconds a lap on average, against 0.027 for using their average.

Sakhir is the exception: its tyres degrade twice as fast as its corners suggest. Its [rough, granite-based asphalt](https://press.pirelli.com/pirelli-bahrain-grand-prix-preview/) is a likely reason. Eleven circuits is a small sample, so treat this as a good lead and not a law.

## Who was really quickest?

How often the winner was also the quickest driver, on three measures of pace:

| Season | Races | All laps | Clean laps | Adjusted | Clearly quickest | Clearly beaten |
|---|---|---|---|---|---|---|
| 2023 | 17 | 14 | 12 | 15 | 4 | 1 |
| 2024 | 19 | 13 | 10 | 7 | 3 | 1 |
| 2025 | 20 | 19 | 9 | 12 | 1 | 1 |
| 2026 | 18 | 16 | 12 | 10 | 3 | 2 |
| **All** | **74** | **62** | **43** | **44** | **11** | **5** |

- All laps: the average of the whole race, stops and safety cars included. It mostly repeats the result.
- Clean laps: the median without pit laps, safety cars and outliers. It still favours newer tyres and less fuel.
- Adjusted: takes out tyre compound, tyre age, fuel and traffic with the tyre model. The last two columns and the charts use this one.

The five winners who were clearly not the quickest:

| Race | Winner | Quicker driver | Gap per lap |
|---|---|---|---|
| 2023 Lusail | VER | NOR | 0.62 s |
| 2024 Spielberg | RUS | VER | 0.35 s |
| 2025 Lusail | VER | PIA | 0.37 s |
| 2026 Madring | ANT | NOR | 0.39 s |
| 2026 Las Vegas | VER | PIA | 0.37 s |

![The winner's pace against the quickest other driver in each measured race of 2026](../../docs/assets/race-pace-latest.png "The names on the right are the winner and the quickest other driver. A bar that crosses zero is too close to call.")

The driver with the best average pace was Verstappen in 2023, Norris in 2024 and 2025, and Antonelli in 2026.

![The ten quickest drivers of each season by average gap to the quickest driver](../../docs/assets/race-pace-season.png "A shorter bar is better. It means the driver was usually closer to the quickest.")

**Checking the adjustment.** The average change in a driver's gap between the two halves of a race, with the adjustment learned from the other drivers only:

| Season | Clean laps | Adjusted | Races where adjusted was steadier |
|---|---|---|---|
| 2023 | 0.34 s | 0.27 s | 13 of 17 |
| 2024 | 0.40 s | 0.24 s | 19 of 19 |
| 2025 | 0.36 s | 0.26 s | 17 of 20 |
| 2026 | 0.37 s | 0.31 s | 14 of 18 |

[Full notes and code](race-pace), with [every race](race-pace/results/races.csv).

## Method

1. Choose races. Of the 93 with timing from 2023 to 2026, 74 are used. Eight were wet, and in most of the others nearly everyone stopped together, so tyres and fuel could not be separated.
2. Clean: drop first laps, pit laps, laps not run under green, wet tyres and laps over 3% slower than the driver's median.
3. Fit: one regression per race, with a pace level for each driver and compound, a shared effect for each race lap (fuel and track evolution), a traffic effect and a degradation rate for each compound.
4. Average the degradation with a model that lets races differ for real, not only by luck.
5. Read off the pace, comparing drivers on the same tyre, tyre age and race lap, in clear air. Refitting 1,000 times on resampled ten-lap blocks shows which gaps are clear.

The tests simulate races where the degradation and each driver's pace are known, and check that the model finds them.

## How I built it

I began with simulated races. If the model could not find an answer I had put there, a real result would mean nothing. Then came three real races, and then all 74, because it took that many to tell a real gain from luck.

To test the tyre model I held out whole drivers. Holding out random laps would have been too easy, because the model would already know that driver's pace. The pace part reuses the same lap cleaning and regression. I developed it on 2024, then ran it unchanged on 2023, 2025 and 2026.

## Problems I ran into

### The first data source closed

I planned to use Formula 1's own live timing archive. By the time I needed real races, it asked for a login. I moved to OpenF1, which is free and open, and wrote a small reader that saves every answer. Every later F1 project uses it.

### Some races cannot be measured at all

When everyone stops at about the same time, tyre age and fuel rise and fall together. The model still gives an answer, which is worse than giving none. I added a check and left out races below a cut-off. It was set after seeing how the races compared, so the closest calls are listed under Limits.

### Stints that never happened

The source starts a new stint whenever a car drives through the pit lane, even on the same tyres. Tyre age gives it away, because it carries on counting. Stints are now joined unless the tyres really changed. I reran everything, and only the last digits moved.

### Missing laps made slow drivers look quick

A slow lap that was never recorded flattered that driver in the plain average. A lap missing for one driver is now left out for everyone, laps under a red flag are dropped, and drivers who retired early get no average.

## Limits

- Pace shown, not pace available. A leader with a safe gap slows down to save tyres, so winners can look slower than they could have gone.
- This does not separate the driver from the car. The [driver versus car project](../05-driver-vs-car) does.
- Soft, medium and hard are relative. Pirelli brings a different set to each circuit, and OpenF1 does not record which.
- Fuel loads are not public. Lap number stands in for fuel, so it also absorbs changes in the track.
- Degradation is treated as a straight line, and teams stop when tyres fade, so the worst laps are often never seen.
- Traffic is judged only at the finish line, which matters most in Monte Carlo.
- Most circuits have two to four races, so their order is uncertain. Two races gave negative degradation, probably from a changing track.
- Some races only just made the cut: Monza and Monte Carlo in 2026 were kept, and Kuala Lumpur 2026 and Jeddah 2023 were not.

## Next steps

- Measure traffic all the way round the lap, from the cars' positions on track.
- Use these pace levels in the driver versus car project, which has a simpler measure that agrees closely with this one.

Earlier seasons cannot be added, because OpenF1 starts in 2023.

## Sources

- [OpenF1](https://openf1.org/docs): timing, tyres and car data, sampled about 3.7 times a second, from 2023 on.
- Pirelli, [Bahrain Grand Prix preview](https://press.pirelli.com/pirelli-bahrain-grand-prix-preview/) (2016): the rough asphalt at Sakhir.
- Heilmeier and others, [Application of Monte Carlo Methods to Consider Probabilistic Effects in a Race Simulation](https://www.mdpi.com/2076-3417/10/12/4229) (2020): the published approach closest to this simulator.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python tyre-wear/run.py
python race-pace/run.py
```

The first run of each downloads timing data, which takes 10 to 20 minutes. The models are in [`src/racelab/tyres.py`](../../src/racelab/tyres.py) and [`src/racelab/pace.py`](../../src/racelab/pace.py).
