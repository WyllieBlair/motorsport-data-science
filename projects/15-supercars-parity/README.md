# Supercars parity

**Question:** is Ford against Holden and Chevrolet a fair fight in Supercars?

**Answer:** close to it, as far as race results can show. From 2003 to 2026 the average Ford finished 1.6 places ahead of the average Holden or Chevrolet, but better teams and drivers explain that. The car alone was worth 0.8 places to Holden and Chevrolet, give or take 1.2, so there is no clear advantage either way. An edge of two or three places in a single season could still go unseen.

![Ford's advantage over Holden and Chevrolet in each season](../../docs/assets/supercars-parity.png)

## Why it matters

Supercars is Australia's top touring car series. Its rules aim for parity: no make of car should be quicker than another, so that teams and drivers decide the races. Fans, teams and makers argue about it every year, and officials change the cars when they think one has an advantage. Counting wins cannot settle the argument, because the best teams and drivers are not shared evenly between the makes.

## Results

Ford's advantage in finishing places. A minus sign means Holden, or Chevrolet from 2023, was ahead:

| Seasons | As they finished | Make alone | 95% range |
|---|---|---|---|
| 2003 to 2012 | +0.7 | -1.4 | -3.0 to +0.1 |
| 2013 to 2022 | +2.5 | +0.2 | -1.5 to +1.8 |
| 2023 to 2026 | +1.7 | -1.7 | -3.7 to +0.4 |
| 2003 to 2026 | +1.6 | -0.8 | -2.0 to +0.4 |

**Three seasons stand out**, and officials changed the Mustang during two of them:

| Season | Wins counted here | Make alone | 95% range |
|---|---|---|---|
| 2006 | Holden 22, Ford 10 | -3.9 | -7.1 to -0.6 |
| 2019 | Ford 20, Holden 7 | +3.5 | -0.2 to +7.2 |
| 2023 | Chevrolet 20, Ford 6 | -3.4 | -6.6 to -0.1 |

- **2019** was the Mustang's first season. Officials [cut back its wing and undertray](https://au.motorsport.com/v8supercars/news/supercars-mustang-parity-aero-changes/4374335/) in April. The advantage rests on one team: without Dick Johnson Racing it falls from 3.5 places to 0.7.
- **2023** was the first season of the current cars. Officials [changed the Mustang's rear wing and spoiler](https://speedcafe.com/supercars-announces-mustang-aero-changes-after-parity-review/) in July.
- **These are hints, not proof.** Two of the 24 seasons have a 95% range that excludes zero, and about one would by luck alone. Tested together, the 24 seasons are consistent with level makes (p = 0.27).

**2026 shows why wins mislead.** Ford won 29 of the 35 races counted, but Triple Eight, one of the strongest teams, had just moved to Ford. The make alone comes out level: -0.6, with a range of -4.3 to +3.1.

Every season is in [`seasons.csv`](results/seasons.csv).

## Method

1. **Read the results.** Wikipedia's season pages list every driver's finishing place, team and make. This gives 16,703 results by 142 drivers in 676 races.
2. **Score each finish** by its place in the field, so that every race counts on the same scale, and average the scores over each round.
3. **Fit one model** to all seasons. Each score is a season average plus the make, the team, the team's season, the driver, the driver's form that season and noise. Drivers and teams that changed make are what separate the car from the people. Triple Eight, Walkinshaw and Brad Jones Racing have each raced for both sides.
4. **Convert to places.** The gap is what it would mean for a car in the middle of the field.

Nissan, Mercedes-Benz, Volvo and Toyota are in the model as makes of their own, but raced for too few teams to judge.

## How it was tested

- **Simulated championships** with known answers. With equal makes, the stated ranges hold. With a real advantage, the model finds it. When the best team happens to run Fords, the model is misled less than a plain average.
- **Race winners** in the results table match the separate list of winners on each season's page.
- **Leaving out one team at a time** in the three seasons that stand out. In 2019 the advantage nearly vanishes without Dick Johnson Racing. In 2006 and 2023 it shrinks without some teams, but keeps its direction. The figures are in [`without-one-team.csv`](results/without-one-team.csv).

## Limits

- **Small gaps are invisible.** A single season's range is about 3.5 places either way, because each make has only a handful of teams.
- **Results are not speed.** Lap times would show a gap far more clearly, but no openly licensed source was found.
- **Only finishers count.** Retirements are left out, so a make's reliability is not measured.
- **Shared-car races are left out**, including the Bathurst 1000, because one place then belongs to two drivers.
- **A make's best team blends with the make.** If one team builds a better car than others of the same make, part of that can be credited to the make.
- **Changes within a season are averaged**, so a fix in July is mixed with the races before it.
- **Teams are followed through changes of name and owner**, such as Holden Racing Team to Walkinshaw, which is a judgement.
- **Wikipedia is written by volunteers.** A few places are given to two cars in the same race, and are used as they stand.
- Seasons before 2003 are left out, because their pages list points instead of places.

## Next steps

Separate the changes made within a season, such as those to the Mustang in 2019 and 2023. The same data is used for [the Bathurst 1000 starting place](../16-bathurst-grid) and [driver ratings](../17-supercars-driver-ratings).

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads 24 pages slowly, to respect Wikipedia's limits. Later runs use the saved copies. The model is in [`src/racelab/parity.py`](../../src/racelab/parity.py) and the page reader in [`src/racelab/supercars.py`](../../src/racelab/supercars.py).

Data: the season pages of the [Supercars Championship on Wikipedia](https://en.wikipedia.org/wiki/Supercars_Championship), by their contributors, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The places were turned into scores and estimates, and the tables in `results/` are shared under the same licence. This project is not associated with Supercars or any team.
