# Tyre degradation model

**Question:** how much time does each compound lose per lap, once fuel burn is separated out?

**Answer:** about 0.08 to 0.13 seconds per lap in three 2024 races. Sakhir was hardest on tyres.

![Seconds lost per lap of tyre age, by race and compound](../../docs/assets/tyre-degradation.png)

## Results

Seconds lost per lap of tyre age, with 95% intervals:

| Race | Soft | Medium | Hard |
|---|---|---|---|
| 2024 Sakhir | 0.134 (0.111 to 0.157) | not used | 0.111 (0.103 to 0.119) |
| 2024 Catalunya | 0.094 (0.074 to 0.115) | 0.085 (0.074 to 0.096) | 0.075 (0.062 to 0.089) |
| 2024 Hungaroring | too few stints | 0.075 (0.056 to 0.095) | 0.078 (0.067 to 0.089) |

Softer tyres wore faster at Sakhir and Catalunya, but the intervals overlap, so the order of the compounds is not certain from single races.

Average error when predicting the later laps of stints by unseen drivers, in seconds:

| Race | Model | One shared trend | No change |
|---|---|---|---|
| 2024 Sakhir | 0.337 | 0.342 | 0.462 |
| 2024 Catalunya | 0.537 | 0.544 | 0.597 |
| 2024 Hungaroring | 0.597 | 0.631 | 0.656 |

Allowing for wear clearly helps. Splitting it by compound, fuel and traffic predicts only slightly better than one shared trend. The value of the full model is in explaining the pace loss, not in forecasting it. The next step is to pool more races.

## Why it is hard

Cars get faster as fuel burns off and slower as tyres wear, and both happen every lap. Within one stint the two cannot be told apart. Drivers stop on different laps, though, so tyres of different ages run on the same lap. The model uses that overlap.

## Method

1. **Clean:** drop the first lap, pit laps, laps not run under green, wet tyres and laps over 3% slower than the driver's median. Keep stints with at least 8 clean laps, and compounds with at least 4 stints.
2. **Fit:** one regression per race, with a pace level for each driver and compound, a shared effect per race lap (fuel and track evolution), a traffic effect and a wear rate for each compound. Standard errors are clustered by driver.
3. **Validate:** hold out whole drivers. The first 5 laps of each stint set its pace, then the model predicts the rest. It is compared with assuming no change and with one shared trend.

The tests simulate races with known wear rates and check that the model recovers them.

## Limits

- Fuel loads are not public. Lap number stands in for fuel, so it also absorbs track evolution.
- Drivers manage their pace, so this measures the wear seen in lap times, not the tyre's physical limit.
- Wear is treated as linear, so a sudden drop in grip late in a stint is missed.
- Teams stop when tyres fade, so the worst laps are often never seen.
- The validation gives the model each later lap's real traffic, which a strategist would not know in advance.
- Traffic is judged only from the gap at the finish line, and misses lapped cars.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The model is in [`src/racelab/tyres.py`](../../src/racelab/tyres.py), so later projects can reuse it.
