# Supercars driver ratings

**Question:** who are the best Supercars drivers once the car is taken out?

**Answer:** in 2026, Matt Payne comes out on top, about nine finishing places better than the average driver would be in the same car. Champion Broc Feeney is next, at about eight. The ranges of the top six overlap, so their order is not settled. Tested on seasons it had not seen, the model picked the better of two teammates 83% of the time.

![Ratings of the 2026 drivers in equal cars](../../docs/assets/supercars-driver-ratings.png)

## Why it matters

The championship table mixes the driver with the car. A good driver in a slow car looks ordinary, and an ordinary driver in the best car looks good. Teams choosing a driver need to know which is which.

## Results

**The top-rated driver won the title in 16 of 24 seasons.** The gaps between the two lists are the interesting part:

| Season | Champion | Champion's rank | Top rated |
|---|---|---|---|
| 2005 | Russell Ingall | 3 | Marcos Ambrose |
| 2006 | Rick Kelly | 3 | Garth Tander |
| 2008 | Jamie Whincup | 2 | Garth Tander |
| 2010 | James Courtney | 8 | Jamie Whincup |
| 2017 | Jamie Whincup | 2 | Scott McLaughlin |
| 2023 | Brodie Kostecki | 4 | Chaz Mostert |
| 2024 | Will Brown | 4 | Chaz Mostert |
| 2026 | Broc Feeney | 2 | Matt Payne |

- **Scott McLaughlin** led every season from 2017 to 2020, and **Jamie Whincup** every season from 2009 to 2014.
- **Champions can rank lower for good reasons.** The title counts retirements, penalties and the races with shared cars, and this rating does not.
- **Form fades slowly.** About 93% of a driver's level carries over from one season to the next.

Every driver's rating in every season is in [`ratings.csv`](results/ratings.csv).

**The makes still come out level.** This model also estimates Ford against Holden and Chevrolet, the subject of [Supercars parity](../15-supercars-parity). Over all seasons the gap is 0.0 places, give or take 1.1. The two seasons that stood out there are a little clearer here: Ford ahead by 3.9 places in 2019 (range 0.7 to 7.1) and Chevrolet ahead by 3.0 in 2023 (range 0.1 to 5.8).

## Method

1. **Score each finish** by its place in the field, and average the scores over each round. This uses 16,703 results by 142 drivers from 2003 to 2026.
2. **Fit one model** that splits each score into the season, the make, the team, the team's season, the driver and noise. Teammates separate drivers from cars, and drivers who change teams link the teams together.
3. **Let drivers change.** A driver's level in one season resembles the season before. How closely is estimated from the data, so the rating can rise and fall through a career.
4. **Convert to places**, for a car in the middle of the field. A driver needs five rounds in a season to be rated.

## How it was tested

For each season from 2010, the model used only earlier seasons to predict the gap between teammates who had both raced the year before. There were 289 pairs.

| | Picks the better teammate | Average error in the gap |
|---|---|---|
| This model | 83.4% | 0.29 |
| Last year's average result | 81.7% | 0.33 |
| Assuming teammates are equal | | 0.49 |

- The error is in the model's score, where 0.1 is about one place in the middle of the field.
- **The gain over last year's results is small but real** in the size of the gap: 0.037, with a margin of 0.028. At picking the better teammate, the two are about as good as each other.
- **An earlier version failed this test.** It gave each driver one level for a whole career, and last year's results picked the better teammate more often. That is why the model now lets drivers change.
- The model's 80% ranges held the real gap 87% of the time, so they are a little wider than needed.

## Limits

- **Past ratings use hindsight.** The model sees a driver's whole career, so a 2010 rating is informed by 2011. Only the test above is limited to earlier seasons.
- **Only finishers count.** A driver who crashes often is not marked down for it.
- **Shared-car races are left out**, including the Bathurst 1000.
- **Teammates are assumed to have equal cars.** If one gets better equipment or staff, that counts as driving.
- **Single-car teams are harder to judge**, because there is no teammate to compare with.
- **Nine places is for the middle of the field.** Nobody can gain nine places from second.
- Wikipedia is written by volunteers, and a few places are given to two cars in the same race.

## Next steps

Count crashes and retirements, so that a rating covers finishing the race as well as pace.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

It takes about a minute, plus the time to download 24 pages if the parity project has not done so already. The code is in [`src/racelab/ratings.py`](../../src/racelab/ratings.py) and [`src/racelab/parity.py`](../../src/racelab/parity.py).

Data: the season pages of the [Supercars Championship on Wikipedia](https://en.wikipedia.org/wiki/Supercars_Championship), by their contributors, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The tables in `results/` are estimates made from it, shared under the same licence. This project is not associated with Supercars or any team.
