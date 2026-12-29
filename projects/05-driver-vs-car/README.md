# Driver versus car performance

**Question:** how much of a result is the driver, and how much is the car?

**Answer:** in qualifying since 2006, the car explains about 90% of the lasting differences in pace and the driver about 10%. The driver's share has grown to about 29% since 2022, mostly because the cars have become closer. This covers qualifying pace only, not race results.

![Estimated pace of the 2026 drivers in equal cars](../../docs/assets/driver-vs-car.png)

## Why it matters

Results mix the driver with the car, and drivers rarely swap cars. Teammates are the best comparison available, because they share the same machinery.

## Results

How much each part varies, as a typical difference in percent of lap time. On a 90-second lap, 0.1% is about 0.09 seconds:

| Seasons | Car | Driver | Driver's form in a season | Car's share |
|---|---|---|---|---|
| 2006 to 2026 | 0.85 | 0.26 | 0.12 | 90% |
| 2006 to 2013 | 1.09 | 0.25 | 0.14 | 94% |
| 2014 to 2021 | 0.70 | 0.34 | 0.09 | 80% |
| 2022 to 2026 | 0.43 | 0.27 | 0.05 | 71% |

The spread between drivers has stayed roughly level. The spread between cars has more than halved.

**Drivers.** The chart shows the drivers of 2026 as if they all had the same car, using every season since 2006. Max Verstappen comes out quickest, but many ranges overlap, so most neighbours cannot be put in order. Drivers with one or two seasons have the widest ranges.

## Method

1. **Compare teammates fairly.** Take the last part of qualifying that both took part in, and measure each lap against the best lap of that part. Weekends where a teammate set no real time, or where the two were over 2% apart, are left out as mistakes, damage or rain.
2. **Fit one model** to 8,454 laps by 105 drivers. Each lap is a season average plus the car, the team's weekend, the driver, the driver's form that season and noise. Drivers who changed teams link the teams together.
3. **Estimate how much each part varies**, rather than assuming it (restricted maximum likelihood). Drivers with few laps are pulled towards the average.

The tests simulate seasons with known drivers and cars, and check that the model recovers them.

## How it was tested

For each season from 2012, the model used only earlier seasons to predict the gap between teammates. That gave 119 pairs where both drivers had raced before.

| | Model | Comparison |
|---|---|---|
| Picks the quicker teammate | 76.5% | 73.9%, using last year's points |
| Average error in the gap, percent of lap time | 0.191 | 0.236, assuming equal teammates |

- The model predicts the size of the gap better than assuming equal teammates, by 0.045 with a margin of 0.036.
- It picks the quicker teammate only 3 more times in 115 than last year's points do, which is too close to call.
- Its 80% ranges held the real gap 90% of the time, so it is less certain than it should be.

## Limits

- **Qualifying only.** Race pace, tyre care, starts and overtaking are not measured.
- **Good drivers tend to get good cars.** The model treats the two as unrelated, so some of a driver's pace may be credited to the car.
- **Equal cars are assumed.** Upgrades that reach one teammate first count as driver pace.
- **Careers are treated as flat**, apart from form that varies from season to season. Ageing and learning are not modelled.
- A teammate who suits the car better looks quicker than they would elsewhere.

## Next steps

Add race pace, and let a driver's level change through a career.

## Reproduce it

Install the repo as described in the [main README](../../README.md). This project uses the [results database](../01-results-database), so build that first. Then, from this folder:

```bash
python run.py
```

The model is in [`src/racelab/drivers.py`](../../src/racelab/drivers.py). Data: [Jolpica F1](https://github.com/jolpica/jolpica-f1), [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
