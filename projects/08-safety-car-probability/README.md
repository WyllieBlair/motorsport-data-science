# Safety car probability model

**Question:** how likely is a safety car on any given lap at each circuit?

**Answer:** about 13% on lap 1 and 0.9% on each lap after that, for a full safety car. Four seasons are not enough to give each circuit its own number: a circuit's recent record predicted worse than using the same chance everywhere.

![Chance of a full safety car at each circuit](../../docs/assets/safety-car-probability.png)

## Why it matters

A safety car makes a pit stop much cheaper, so a strategist needs a sensible probability for each lap. It is tempting to use a circuit's reputation, and this project tests whether recent history supports that.

## Results

From 93 races between 2023 and 2026:

| | Full safety car | Virtual safety car | Either |
|---|---|---|---|
| Deployments | 62 | 60 | 122 |
| Races with at least one | 47% | 46% | 70% |
| Chance on lap 1 | 13% | 2% | 14% |
| Chance on each later lap | 0.9% | 1.1% | 2.0% |
| Chance within the next 10 laps, after lap 1 | 9% | 10% | 18% |

**Circuits.** All three races in Jeddah had a safety car and none of the four in Budapest or Abu Dhabi did. The model still puts every circuit between 39% and 56%, because gaps like those can easily arise by chance with so few races. Part of the remaining spread comes from the number of laps.

## Method

1. **Record** every full and virtual safety car from race control messages, with its lap.
2. **Separate lap 1**, when the field is closest together, from the rest of the race.
3. **Share information between circuits.** Each circuit's rate is pulled towards the average. How strongly is learned from how much circuits really differ (a gamma-Poisson model).

## How it was tested

Each season was predicted from the other three. The score is log loss, where lower is better and always saying 50% scores 0.693:

| Chance of at least one in the race | Full safety car | Virtual safety car | Either |
|---|---|---|---|
| Model | 0.712 | 0.726 | 0.653 |
| Same chance everywhere | 0.705 | 0.722 | 0.663 |
| This circuit's record only | 0.834 | 0.907 | 0.702 |

- **A circuit's own record misleads.** It was clearly worse than one shared chance for full and virtual safety cars, and too close to call for either.
- **The model does not beat the shared chance.** Neither beats a coin toss at saying whether a race will have a full safety car.
- **Lap 1 is different.** Giving it its own chance improved lap-by-lap predictions for full safety cars, though only just beyond the margin of error.

## Does one safety car lead to another?

There is a hint of it. In the 5 laps after any caution was called, the chance of a full safety car was 2.0% per lap, against 0.8% on other laps. That is 2.5 times as likely, with a 95% range of 1.1 to 4.8.

It rests on only 11 safety cars, and using it did not improve predictions for unseen seasons. So the model leaves it out for now. Windows of 8 and 12 laps gave the same picture. Some of the effect could also be chaotic races, such as wet ones, having more of everything.

## Limits

- Four seasons give at most four races per circuit. Circuits may well differ, but this data cannot show it.
- The ranges in the chart take the estimated average and the amount of sharing as exact, so they are somewhat too narrow.
- After lap 1 every lap is treated alike.
- Weather, red flags and sprint races are left out.

## Next steps

Add earlier seasons to give each circuit a longer record, if a source with suitable terms can be found. The [strategy simulator](../07-strategy-simulator) could use a separate chance for lap 1.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads the data from [OpenF1](https://openf1.org), which takes several minutes. The model is in [`src/racelab/cautions.py`](../../src/racelab/cautions.py).
