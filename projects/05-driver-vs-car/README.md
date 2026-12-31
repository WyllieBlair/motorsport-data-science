# Driver versus car performance

**Question:** how much of a result is the driver, and how much is the car?

**Answer:** mostly the car. Since 2006, about 84% of the differences in race pace come from the car, 6% from the driver and 10% from neither. Finishing places are less predictable: 60% car, 9% driver and 31% from neither, such as strategy, incidents and luck.

![Estimated pace of the 2026 drivers in equal cars](../../docs/assets/driver-vs-car.png)

[Put any driver in any car](../../docs/driver-swap/index.html).

## Why it matters

Results mix the driver with the car, and drivers rarely swap cars. Teammates are the best comparison available, because they share the same machinery.

## Results

**One race.** Where the differences come from in a single race, with 95% ranges:

| Seasons | Measure | Car | Driver | Neither |
|---|---|---|---|---|
| 2006 to 2026 | Race pace | 84% (80 to 87) | 6% (4 to 10) | 10% |
| | Finishing place | 60% (54 to 65) | 9% (6 to 13) | 31% |
| 2006 to 2013 | Race pace | 83% (77 to 88) | 7% (4 to 13) | 10% |
| | Finishing place | 55% (44 to 65) | 10% (5 to 20) | 35% |
| 2014 to 2021 | Race pace | 83% (75 to 88) | 6% (3 to 13) | 10% |
| | Finishing place | 64% (51 to 74) | 9% (4 to 20) | 27% |
| 2022 to 2026 | Race pace | 71% (58 to 81) | 14% (7 to 26) | 15% |
| | Finishing place | 42% (25 to 60) | 21% (9 to 42) | 37% |

**Does the driver matter more now?** Probably, but five seasons cannot prove it, because the ranges overlap. Both measures put the driver's part since 2022 at about twice what it was.

**Lasting pace.** Averaging out the luck of single weekends leaves the car and the driver. The typical spread of each, in percent of lap time, is below. On a 90-second lap, 0.1% is about 0.09 seconds:

| Seasons | Measure | Car | Driver | Car's share |
|---|---|---|---|---|
| 2006 to 2013 | Qualifying | 1.09 | 0.25 | 94% (87 to 97) |
| | Race | 1.00 | 0.29 | 92% (84 to 96) |
| 2014 to 2021 | Qualifying | 0.70 | 0.34 | 80% (63 to 90) |
| | Race | 0.84 | 0.23 | 92% (84 to 96) |
| 2022 to 2026 | Qualifying | 0.43 | 0.27 | 71% (52 to 85) |
| | Race | 0.60 | 0.27 | 81% (63 to 91) |

The spread between drivers has stayed roughly level, while the cars have moved closer together. That is why the driver's share looks larger.

**Drivers.** The chart shows the current pace of the 2026 drivers as if they all had the same car, using every season since 2006. Max Verstappen comes out quickest on both measures, by more in races than in qualifying. Most other ranges overlap, so neighbours cannot be put in order. Some drivers differ between the two: Sergio Pérez looks better in races and Valtteri Bottas in qualifying.

**Careers.** A driver's level shifts by about 0.08% to 0.09% from one season to the next, against 0.24% to 0.28% between drivers. A model with changing careers describes the past clearly better than one with fixed levels.

**Does it agree with published work?** Yes, where the two can be compared. [Van Kesteren and Bergkamp](https://pmc.ncbi.nlm.nih.gov/articles/PMC10660124/) put 88% of the variation in 2014 to 2021 race results down to the constructor, leaving out the luck of single races. The same measure here, for finishing places in those seasons, is 86% (68 to 94).

## Method

1. **Measure qualifying pace.** Take the last part of qualifying that both teammates took part in, and measure each lap against the best lap of that part.
2. **Measure race pace.** Compare every lap with the middle of the field on the same lap, which cancels fuel load, safety cars and weather. A driver's median then ignores pit stops and other slow laps.
3. **Keep fair comparisons.** Both teammates must take part, for at least half of the race. Weekends where they were over 2% apart are left out as mistakes, damage or rain.
4. **Fit one model** to 8,454 qualifying results by 105 drivers, 7,028 race pace results and 6,214 finishes. Each result is a season average plus the car, the team's weekend, the driver, the driver's form that season and noise. Drivers who changed teams link the teams together.
5. **Let careers change.** For the chart, each driver's level can also take a lasting step every season.
6. **Estimate how much each part varies**, rather than assuming it (restricted maximum likelihood). Drivers with few laps are pulled towards the average.

The tests simulate seasons with known drivers and cars, and check that the model recovers them.

## How it was tested

For each season from 2012, the model used only earlier seasons to predict the gap between teammates who had both raced before.

| | Qualifying | Race pace | Race finish |
|---|---|---|---|
| Teammate pairs | 119 | 117 | 117 |
| Model picks the better teammate | 76.5% | 71.7% | 68.3% |
| Last year's points pick the better teammate | 73.9% | 67.3% | 71.2% |
| Model's average error in the gap | 0.191% | 0.167% | 1.48 places |
| Error if teammates are assumed equal | 0.236% | 0.190% | 1.68 places |

- In qualifying, the model predicts the size of the gap better than assuming equal teammates, by 0.045 with a margin of 0.036. In races the improvement is within the margin of error on both measures.
- Neither the model nor last year's points is clearly better at picking the quicker teammate.
- **Changing careers did not improve predictions.** The average error was the same to within 0.001. The likely reason is that the direction of the next step cannot be read from past results.
- The model's 80% ranges held the real gap 90% of the time in qualifying and 86% in race pace, so they are wider than needed, and 79% in finishes.

**A second measure.** The [race pace report](../04-tyres-and-race-pace/README.md#who-was-really-quickest) also adjusts for tyres and traffic, in dry races since 2023. For 42 pairs of teammates, its season gaps and these have a correlation of 0.94, so the simpler measure loses little.

## How I built it

1. **Qualifying first,** because it has the least noise: one lap, low fuel and little traffic. Finishing places came next, then race pace once the database held lap times.
2. **One model for everyone.** Comparing teammates in pairs only ranks two drivers at a time. One model links them all, because drivers who change teams connect the cars.
3. **Let the data set the sizes.** How much cars and drivers vary is estimated, not assumed. A driver with few races is pulled towards the average instead of topping the list by luck.
4. **Make it fast enough to test.** Each weekend's two teammates are turned into a sum and a difference, which can be handled separately. That lets the model be refitted for every test season.
5. **Test on simulated seasons,** where I know who the best driver is.

## Problems I ran into

### Laps from different moments are not comparable

Tracks get quicker as qualifying goes on. A driver knocked out in Q1 looks slow next to a teammate's lap from Q3, even if both drove equally well. Teammates are now compared in the last part of qualifying that both took part in.

### Race lap times are mostly not about pace

Fuel, safety cars and rain change lap times by more than drivers do. Modelling each one would have added errors of its own. Instead, every lap is compared with the middle of the field on that same lap, and all of them cancel at once.

### I had claimed too much

An early version said that the driver has mattered more since 2022. It gave no ranges. When I added them for every era, they overlapped, so the claim was not proven. The page now says "probably", and explains why five seasons cannot settle it.

### A better model that predicted no better

Letting drivers improve and fade over a career described the past clearly better, so better predictions seemed likely. The error was the same to within 0.001. I kept the changing version for the chart only, and the result is reported as it came out.

## Limits

- **Finishes count only when both cars are classified**, and race pace needs half the race, so many retirements are left out.
- **Race pace includes traffic and strategy.** A car stuck behind a slower one looks slower than it is, and a teammate on a worse strategy looks slower too.
- **Finishing places are a rough measure.** One place at the front and one at the back count the same.
- **Good drivers tend to get good cars.** The model treats the two as unrelated, so some of a driver's pace may be credited to the car.
- **Equal cars are assumed.** Upgrades that reach one teammate first count as driver pace.
- **The tables treat a driver's level as fixed within each period**, apart from form that varies from season to season. Only the chart uses changing careers, and age itself is not modelled.
- A teammate who suits the car better looks quicker than they would elsewhere.

## Putting a driver in another car

The driver swap page adds a driver's level to a different car's level and runs 4,000 weekends. It draws from the model's shared doubt, because a car and its two drivers can't be fully separated. It has not been tested against real mid-season moves, and it assumes a driver is worth the same in every car.

## Next steps

Use a driver's age and experience to predict the direction of the next step in their career, not just its size.

## Sources

- [Jolpica F1](https://github.com/jolpica/jolpica-f1): race results since 1950, the successor to the Ergast API.
- Van Kesteren and Bergkamp, [Bayesian analysis of Formula One race results](https://pmc.ncbi.nlm.nih.gov/articles/PMC10660124/) (2023).
- Bell and others, [Formula for success](https://eprints.whiterose.ac.uk/id/eprint/96995/) (2016): a multilevel model of 1950 to 2014, which also finds that teams matter more than drivers.

## Reproduce it

Install the repo as described in the [main README](../../README.md). This project uses the [results database](../01-results-database), so build that first. Then, from this folder:

```bash
python run.py
```

`python swap_model.py` then saves this season's race pace of each car and driver, with how unsure they are together, for the driver swap page.

The model is in [`src/racelab/drivers.py`](../../src/racelab/drivers.py). It takes about two minutes. Data: [Jolpica F1](https://github.com/jolpica/jolpica-f1), [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
