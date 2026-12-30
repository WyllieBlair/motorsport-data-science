# Pit stop prediction with machine learning

**Question:** can machine learning see a rival's pit stop coming?

**Answer:** often enough to be useful. When it warned that a car would stop within three laps, it was right 36% of the time on 2025 and 2026 races it had never seen. A rule based on tyre age was right 16% of the time with the same number of warnings, and guessing would manage 7%.

![The chance of a pit stop for every car on every lap of the 2026 Hungarian Grand Prix, with the real stops marked](../../docs/assets/pit-stop-prediction.png)

Each row is a car, and darker means a stop looks more likely. This race was picked by a rule, not for looking good: the model's gain over the tyre age rule was the middle one of all 44 test races.

## Why it matters

An [undercut](../06-undercut-analysis) works only if you stop before your rival does. Teams therefore spend much of a race guessing when the cars around them will come in. The answer depends on many things at once, such as tyres, gaps, laps left and what everyone else has just done. That mix is where machine learning should beat a simple rule, so it was worth testing whether it does.

## Does it beat simpler methods?

Yes, and by more than luck. Every method was tested on the same 47,509 laps from 44 races:

![Share of warnings that were right for four methods](../../docs/assets/pit-stop-prediction-scores.png)

| Method | Warnings right, 2025 | Warnings right, 2026 | Log loss, both |
|---|---|---|---|
| Tyre age rule | 18% | 15% | 0.242 |
| Simple regression | 27% | 16% | 0.247 |
| Regression, all inputs | 35% | 27% | 0.224 |
| **Machine learning** | **39%** | **34%** | **0.201** |

- **Tyre age rule:** how often cars stopped at that tyre age, on that compound, in past races.
- **Simple regression:** adds laps left, stops made and safety cars.
- **Regression, all inputs:** sees everything the machine learning model sees, but can only add the effects up.

Machine learning had the better log loss than the tyre age rule in 41 of the 44 races, and than the regression with all inputs in 40. So both parts helped: better information took the warnings from 16% right to 30%, and learning how the pieces combine took them to 36%.

**Two cars close together.** When only one of two cars within 3.5 seconds stopped in the next three laps, the model picked the right one 78% of the time. The tyre age rule managed 68%, and the simple regression 75%.

## What does it look at?

I trained it again without each group of inputs, on 2023 and 2024 races, to see which it missed most:

| Left out | Log loss gets worse by |
|---|---|
| Own tyres: age, compound, changes so far | 0.014 |
| Rivals' stops: who has just come in | 0.011 |
| Laps left | 0.010 |
| Cars nearby: gaps, and places a stop would cost | 0.002 |
| Pace | 0.002 |
| Safety car | 0.000 |

What rivals have just done matters almost as much as the car's own tyres. Pit stops spread: once one car comes in, others follow.

## Method

1. **Freeze each moment.** Every time a car finishes a lap, record what its rivals could know: tyres, gaps, recent stops, pace and laps left. A test changes the rest of the race and checks that the inputs stay the same.
2. **Label it.** Did the car change tyres on one of its next three laps?
3. **Learn.** The model averages two kinds of machine learning. One is boosted decision trees, which split laps into ever finer groups. The other is a small neural network.
4. **Test on later seasons.** 2025 was predicted from 2023 and 2024, and 2026 from the three seasons before it.

## How fair is the test?

Every setting was chosen on 2023 and 2024, and saved before any 2025 or 2026 race was scored.

The first test run then exposed two faults in the data. When the field is sent through the pit lane behind the safety car, the source records a stop for every car. It also words red flags differently in 2026, so tyre changes during them were counted as stops. I corrected both in all four seasons and ran the test again, with the same settings. The result barely moved: 36% against 16% both times.

## Limits

- **Most warnings are still wrong.** Teams hide their plans, and a stop two laps later than expected counts as a miss.
- **Too sure of itself at the top.** When it said 40% to 60%, cars stopped 38% of the time. Above 60%, they stopped 57% of the time.
- **Surprises stay surprises.** It cannot foresee a safety car. It did worse than the simple rule at Silverstone in 2026, where many cars stopped in the last few laps, and slightly worse at Monza in 2026 and Catalunya in 2025.
- **Dry races only.** Eight races with more than 5% of laps on wet tyres are left out, three of them from the test seasons.
- **No clear gain:** adding when cars stopped at the same circuit in the other season helped in one year and hurt in the other, so it is left out.

## Next steps

- Use these chances in the [pit wall dashboard](../14-pit-wall-dashboard), which has a simpler guess at whether a rival will stop.
- Correct the overconfidence, and check that on 2027 races, since 2025 and 2026 have now been used.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python ../14-pit-wall-dashboard/fetch.py
python run.py
```

The first command downloads four seasons, which takes about 25 minutes. The second takes about a minute. `python run.py --develop` repeats the comparison on 2023 and 2024 only. Full tables are in [`results`](results), and the model is in [`src/racelab/stops.py`](../../src/racelab/stops.py). Timing data comes from [OpenF1](https://openf1.org) ([CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)).
