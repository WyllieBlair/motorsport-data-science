# Safety car probability model

**Question:** how likely is a safety car on any given lap at each circuit?

**Answer:** about 16% on lap 1 and 0.9% on each lap after that, for a full safety car. Seventeen seasons show a real difference between circuits, but a small one: from about 42% of races at Monza, Yas Marina and Barcelona to about 65% in Monaco and Singapore. It is too small to improve on using the same chance everywhere.

![Chance of a full safety car at each circuit](../../docs/assets/safety-car-probability.png)

## Why it matters

A safety car makes a pit stop much cheaper, so a strategist needs a sensible probability for each lap. It is tempting to use a circuit's reputation, and this project tests whether the record supports that.

## Results

Full safety cars come from the 352 races between 2010 and 2026. Virtual ones come from the 93 races since 2023, the only seasons with official messages:

| | Full safety car | Virtual safety car |
|---|---|---|
| Deployments | 251 | 60 |
| Races with at least one | 51% | 46% |
| Chance on lap 1 | 16% | 2% |
| Chance on each later lap | 0.9% | 1.1% |
| Chance within the next 10 laps, after lap 1 | 9% | 10% |

At least one of the two came out in 70% of races since 2023.

**Circuits.** Every race in Jeddah had a safety car, but there have only been five, so the model says 50%. Monaco had one in 10 of 16 races and is put at 65%. Among circuits with at least five races, the model's estimates run from 42% to 65%. With only four seasons they ran from 39% to 56%, and even those gaps were mostly chance.

## Method

1. **Record** the lap of every safety car. Full ones since 2010 come from a [public race archive](https://huggingface.co/datasets/tracinginsights/RaceData). Virtual ones since 2023 come from race control messages. Both sources count 62 full safety cars since 2023, with small differences in four races.
2. **Separate lap 1**, when the field is closest together, from the rest of the race. Wet races that started behind the safety car do not count as a deployment on lap 1.
3. **Share information between circuits.** Each circuit's rate is pulled towards the average. How strongly is learned from how much circuits really differ (a gamma-Poisson model).

## How it was tested

For full safety cars, each season from 2015 was predicted from earlier seasons only, 256 races in all. For the others, each season since 2023 was predicted from the other three. The score is log loss, where lower is better and always saying 50% scores 0.693:

| Chance of at least one in the race | Full safety car | Virtual safety car | Either |
|---|---|---|---|
| Model | 0.700 | 0.726 | 0.653 |
| Same chance everywhere | 0.698 | 0.722 | 0.663 |
| This circuit's record only | 0.773 | 0.907 | 0.702 |

- **A circuit's own record misleads.** Even with up to 16 earlier seasons to learn from, it was clearly worse than one shared chance.
- **The model does not beat the shared chance.** Neither beats a coin toss at saying whether a race will have a full safety car. Starting the record in 2000 or 2005 instead, or using only the last ten seasons, gave the same answer.
- **Lap 1 is different.** Giving it its own chance clearly improved lap-by-lap predictions for full safety cars.

## Does one safety car lead to another?

Yes, to a degree. In the 5 laps after a restart, the chance of another full safety car was 2.0% per lap, against 0.9% on other racing laps. That is 2.2 times as likely, with a 95% range of 1.4 to 3.4. The four-season version of this project could only hint at it.

It still makes little difference to a prediction. Only 23 of the 251 safety cars came that soon after a restart, and using the effect improved predictions for unseen seasons by less than the margin of error, so the model leaves it out. Some of the effect could also be chaotic races, such as wet ones, having more of everything.

## Limits

- Even 17 seasons give at most 18 races at a circuit, and layouts, cars and the rules for calling a safety car changed along the way.
- Virtual safety cars were introduced in 2015, but the archive only estimates them from lap times. This project uses official messages, which start in 2023.
- The ranges in the chart take the estimated average and the amount of sharing as exact, so they are somewhat too narrow.
- After lap 1 every lap is treated alike.
- Weather forecasts, red flags and sprint races are left out.

## Next steps

Use a rain forecast and the type of circuit, such as street or permanent, which could say more than a circuit's own record. The [strategy simulator](../23-control-room/README.md#which-plan-should-we-start-with) does not use a separate chance for lap 1 yet, and could.

## Reproduce it

Install the repo as described in the [main README](../../README.md), and build the [results database](../01-results-database) first. Then, from this folder:

```bash
python run.py
```

The first run downloads race control messages from [OpenF1](https://openf1.org), which takes several minutes. The model is in [`src/racelab/cautions.py`](../../src/racelab/cautions.py).

Data: [OpenF1](https://openf1.org), [Jolpica F1](https://github.com/jolpica/jolpica-f1) and [RaceData](https://github.com/TracingInsights/RaceData), all [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
