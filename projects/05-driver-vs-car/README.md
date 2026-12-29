# Driver versus car performance

**Question:** how much of a result is the driver, and how much is the car?

**Answer:** since 2006, about 60% of the differences in finishing place in a race come from the car, 9% from the driver and 32% from neither, such as strategy, incidents and luck. The driver matters more now: since 2022 the driver's part has been about 19%, against 42% for the car.

![Estimated pace of the 2026 drivers in equal cars](../../docs/assets/driver-vs-car.png)

## Why it matters

Results mix the driver with the car, and drivers rarely swap cars. Teammates are the best comparison available, because they share the same machinery.

## Results

**One race.** Where the differences in finishing place come from, when both of a team's cars are classified:

| Seasons | Car | Driver | Neither |
|---|---|---|---|
| 2006 to 2026 | 60% | 9% | 32% |
| 2006 to 2013 | 55% | 10% | 35% |
| 2014 to 2021 | 64% | 9% | 27% |
| 2022 to 2026 | 42% | 19% | 38% |

**Lasting pace.** Averaging out the luck of single weekends leaves the car and the driver. In qualifying, the typical spread of each, in percent of lap time, is below. On a 90-second lap, 0.1% is about 0.09 seconds:

| Seasons | Car | Driver | Driver's form in a season | Car's share |
|---|---|---|---|---|
| 2006 to 2026 | 0.85 | 0.26 | 0.12 | 90% |
| 2006 to 2013 | 1.09 | 0.25 | 0.14 | 94% |
| 2014 to 2021 | 0.70 | 0.34 | 0.09 | 80% |
| 2022 to 2026 | 0.43 | 0.27 | 0.05 | 71% |

The spread between drivers in qualifying has stayed roughly level, while the spread between cars has more than halved. The driver matters more mostly because the cars are closer.

**Drivers.** The chart shows the qualifying pace of the 2026 drivers as if they all had the same car, using every season since 2006. Max Verstappen comes out quickest, but many ranges overlap, so most neighbours cannot be put in order. Drivers with one or two seasons have the widest ranges.

## Method

1. **Compare teammates fairly.** Take the last part of qualifying that both took part in, and measure each lap against the best lap of that part. Weekends where a teammate set no real time, or where the two were over 2% apart, are left out as mistakes, damage or rain.
2. **Fit one model** to 8,454 qualifying laps by 105 drivers, and the same model to 6,220 race finishes. Each result is a season average plus the car, the team's weekend, the driver, the driver's form that season and noise. Drivers who changed teams link the teams together.
3. **Estimate how much each part varies**, rather than assuming it (restricted maximum likelihood). Drivers with few laps are pulled towards the average.

The tests simulate seasons with known drivers and cars, and check that the model recovers them.

## How it was tested

For each season from 2012, the model used only earlier seasons to predict the gap between teammates who had both raced before.

| | Qualifying | Race finish |
|---|---|---|
| Teammate pairs | 119 | 117 |
| Model picks the better teammate | 76.5% | 69.2% |
| Last year's points pick the better teammate | 73.9% | 71.2% |
| Model's average error in the gap | 0.191% | 1.47 places |
| Error if teammates are assumed equal | 0.236% | 1.67 places |

- In qualifying, the model predicts the size of the gap better than assuming equal teammates, by 0.045 with a margin of 0.036. In races the improvement is within the margin of error.
- Neither the model nor last year's points is clearly better at picking the quicker teammate.
- The model's 80% ranges held the real gap 90% of the time in qualifying, so they are wider than needed, and 79% in races.

## Limits

- **Races count only when both cars are classified**, so retirements, whether caused by the car or the driver, are left out.
- **Finishing places are a rough measure.** One place at the front and one at the back count the same.
- **Era figures have no error ranges**, and the last era covers only five seasons.
- **Good drivers tend to get good cars.** The model treats the two as unrelated, so some of a driver's pace may be credited to the car.
- **Equal cars are assumed.** Upgrades that reach one teammate first count as driver pace.
- **Careers are treated as flat**, apart from form that varies from season to season. Ageing and learning are not modelled.
- A teammate who suits the car better looks quicker than they would elsewhere.

## Next steps

Use race lap times in place of finishing places, and let a driver's level change through a career.

## Reproduce it

Install the repo as described in the [main README](../../README.md). This project uses the [results database](../01-results-database), so build that first. Then, from this folder:

```bash
python run.py
```

The model is in [`src/racelab/drivers.py`](../../src/racelab/drivers.py). Data: [Jolpica F1](https://github.com/jolpica/jolpica-f1), [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
