# Tyre degradation model

**Question:** how much time does each compound lose per lap, once fuel burn is separated out?

**Status:** in progress. The method is written and tested on simulated races. Results on real races are next.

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
- Traffic is judged only from the gap at the finish line, and misses lapped cars.

## Reproduce it

From this folder:

```bash
python fetch_data.py
python run.py
```
