# Supercars parity

**Question:** is Ford against Holden and Chevrolet a fair fight in Supercars?

**Answer:** nearly, but the number of cars matters. From 2003 to 2026 the average Ford finished 1.6 places ahead of the average Holden or Chevrolet. Allowing for teams and drivers, that lead disappears: the make alone was worth 0.8 places to Holden and Chevrolet, give or take 1.2. In most seasons there were also far more Holdens and Chevrolets than Fords. At equal numbers, the model gives Holden and Chevrolet an edge of about two places.

![Ford's advantage over Holden and Chevrolet in each season](../../docs/assets/supercars-parity.png "Above zero, Ford had the better car. Below it, Holden or Chevrolet did. A bar that crosses zero is too close to call.")

## Why counting wins can't settle it

Supercars is Australia's top touring car series. Its rules aim for parity: no make of car should be quicker than another, so that teams and drivers decide the races. Fans, teams and makers argue about it every year, and officials change the cars when they think one has an advantage. Counting wins cannot settle the argument, because the best teams and drivers are not shared evenly between the makes.

## How many of each were on the grid

![Cars of each make starting each race, by season](../../docs/assets/supercars-grid.png "Higher means more cars of that make on the grid.")

From 2009 to 2025 there were always more Holdens or Chevrolets than Fords, and in 2017 almost three times as many. That distorts two common ways of judging the makes:

- Counting wins favours the make with more cars. If every car were equally likely to win, Ford would have won 249 of the 676 races counted here. It won 287. Holden and Chevrolet would have won 373, and won 374. The other 15 went to other makes.
- Averaging every car favours the make with fewer, if its smaller teams have gone and only its strongest are left.

The table shows cars per race. Holden and Chevrolet are both General Motors (GM) makes and share a column, because one replaced the other in 2023. "By numbers" is the wins each would have if every car on the grid were equally likely to win:

| Seasons | Fords | GM cars | Ford wins (by numbers) | GM wins (by numbers) |
|---|---|---|---|---|
| 2003 to 2008 | 14.9 | 16.0 | 83 (84) | 91 (90) |
| 2009 to 2012 | 10.8 | 17.6 | 44 (39) | 57 (62) |
| 2013 to 2017 | 5.8 | 13.3 | 40 (32) | 95 (74) |
| 2018 to 2022 | 7.9 | 15.5 | 63 (45) | 78 (88) |
| 2023 to 2025 | 10.4 | 14.1 | 28 (33) | 51 (46) |
| 2026 | 11.1 | 8.3 | 29 (16) | 2 (12) |
| 2003 to 2026 | 10.1 | 14.9 | 287 (249) | 374 (373) |

The numbers move the result towards Holden and Chevrolet. Ford's advantage in finishing places, over all seasons:

| Comparison | Ford's advantage | 95% range |
|---|---|---|
| Every car, as they finished | +1.6 | |
| Best six of each make, as they finished | -0.9 | |
| Best three of each make, as they finished | -0.3 | |
| Make alone, from the full model | -0.8 | -2.0 to +0.4 |
| Make alone, at equal numbers of cars | -2.0 | -3.5 to -0.6 |

The last line comes from a pattern across the 24 seasons: the fewer Fords there were for each Holden or Chevrolet, the better Ford did. It was found after the main result, and other things changed over the same years, so treat it as a hint and not as proof. Every season's counts are in [`cars-on-the-grid.csv`](results/cars-on-the-grid.csv).

## Results

Ford's advantage in finishing places. A minus sign means Holden, or Chevrolet from 2023, was ahead:

| Seasons | As they finished | Make alone | 95% range |
|---|---|---|---|
| 2003 to 2012 | +0.7 | -1.4 | -3.0 to +0.1 |
| 2013 to 2022 | +2.5 | +0.2 | -1.5 to +1.8 |
| 2023 to 2026 | +1.7 | -1.7 | -3.7 to +0.4 |
| 2003 to 2026 | +1.6 | -0.8 | -2.0 to +0.4 |

## When officials changed the Mustang

Officials changed the Mustang during 2019 and 2023. Comparing each driver with themselves, before and after, shows how far Fords gained on their rivals:

| Change | Ford's gain | 95% range |
|---|---|---|
| April 2019: smaller wing and undertray | -0.4 places | cannot be judged |
| July 2023: new rear wing position and bigger spoiler | +2.7 places | -1.0 to +6.3 |

In 2019 there is no sign that the cut slowed the Mustang, but only two teams ran Fords, which is too few to judge. In 2023 Fords moved the way officials intended, but luck could explain it. The comparison starts at Townsville, where the changes were due to be raced first. Any other change made that season is mixed in.

## The seasons that stand out

Three seasons stand out, and officials changed the Mustang during two of them:

| Season | Wins counted here | Make alone | 95% range |
|---|---|---|---|
| 2006 | Holden 22, Ford 10 | -3.9 | -7.1 to -0.6 |
| 2019 | Ford 20, Holden 7 | +3.5 | -0.2 to +7.2 |
| 2023 | Chevrolet 20, Ford 6 | -3.4 | -6.6 to -0.1 |

The Mustang's first season was 2019. Officials [cut back its wing and undertray](https://au.motorsport.com/v8supercars/news/supercars-mustang-parity-aero-changes/4374335/) in April. The advantage rests on one team: without Dick Johnson Racing it falls from 3.5 places to 0.7. The current cars arrived in 2023. Officials [changed the Mustang's rear wing and spoiler](https://speedcafe.com/supercars-announces-mustang-aero-changes-after-parity-review/) in July.

These are only hints. Two of the 24 seasons have a 95% range that excludes zero, and about one would by luck alone. Tested together, the 24 seasons are consistent with level makes (p = 0.27).

The 2026 season shows why wins mislead. Ford won 29 of the 35 races counted, but Triple Eight, one of the strongest teams, had just moved to Ford. The make alone comes out level: -0.6, with a range of -4.3 to +3.1.

Every season is in [`seasons.csv`](results/seasons.csv).

## Method

1. Read the results. Wikipedia's season pages list every driver's finishing place, team and make. This gives 16,703 results by 142 drivers in 676 races.
2. Score each finish by its place in the field, so that every race counts on the same scale, and average the scores over each round.
3. Fit one model to all seasons. Each score is a season average plus the make, the team, the team's season, the driver, the driver's form that season and noise. Drivers and teams that changed make are what separate the car from the people. Triple Eight, Walkinshaw and Brad Jones Racing have each raced for both sides.
4. Convert to places. The gap is what it would mean for a car in the middle of the field.
5. Allow for numbers. A line fitted through the 24 seasons' gaps, against the number of Fords for each Holden or Chevrolet, gives the gap at equal numbers.

Nissan, Mercedes-Benz, Volvo and Toyota are in the model as makes of their own, but raced for too few teams to judge.

## How it was tested

I simulated championships with known answers. With equal makes, the stated ranges hold, and with a real advantage, the model finds it. When the best team happens to run Fords, the model is misled less than a plain average. When the weakest Ford teams leave, a plain average wrongly puts Ford ahead. The model does not, so the pattern with numbers is not something it creates by itself.

I also left out one team at a time in the three seasons that stand out. In 2019 the advantage nearly vanishes without Dick Johnson Racing. In 2006 and 2023 it shrinks without some teams, but keeps its direction. The figures are in [`without-one-team.csv`](results/without-one-team.csv).

The race winners in the results table match the separate list of winners on each season's page.

## Turning Wikipedia into data

Supercars' own website allows copying for personal use only, so I left it alone. Wikipedia's season pages list every finishing place and can be reused with credit, but they are written for people. The reader fills in merged cells, strips footnotes, and follows drivers who changed team during a season.

Fifth of 32 is not fifth of 24, so places become scores with the same spread in every race. The model then leans on drivers and teams that switched make, because they show what the car alone changes.

## Problems I ran into

### The obvious comparison was unfair

The average Ford finished 1.6 places ahead, which sounds like an answer. But there were far more Holdens and Chevrolets than Fords, and a make that has lost its smaller teams looks better on average. I counted the cars in every season, compared only the best three and six of each make, and added a line through the seasons to estimate the gap at equal numbers. Each of those moved the result towards Holden and Chevrolet.

### One team, many names

The Holden Racing Team became Walkinshaw, and Ford Performance Racing became Tickford. Left alone, the model would treat each new name as a new team and lose the link between seasons. I built a list of which names belong together, and did the same for drivers whose names are spelled in two ways.

### Shared cars

At Bathurst and similar races, two drivers share one finishing place. Giving it to both would count the car twice, so those races are found by their repeated places and left out.

### Wikipedia turned me away

Requesting pages quickly got them refused. The reader now fetches them slowly, waits when asked to, and keeps a copy so each page is only downloaded once.

## Limits

- Small gaps can't be seen in this data. A single season's range is about 3.5 places either way, because each make has only a handful of teams.
- Results show finishing places, not speed. Lap times would show a gap far more clearly, but no openly licensed source was found.
- The sport's own check uses lap times. In 2026 it compares the makes over the latest six races, and a gap of more than [0.1 seconds on a 60-second lap](https://speedcafe.com/supercars-news-2026-townsville-500-parity-review-system-trigger-ford-chevrolet-toyota/) starts a review.
- Only cars that finished are counted. Retirements are left out, so a make's reliability is not measured.
- Shared-car races are left out, including the Bathurst 1000, because one place then belongs to two drivers.
- A make's best team blends with the make. If one team builds a better car than others of the same make, part of that can be credited to the make.
- Why the numbers matter is not known. Teams choose their make, and a season's rules, budgets and numbers all changed together.
- Teams are followed through changes of name and owner, such as Holden Racing Team to Walkinshaw, which is a judgement.
- Wikipedia is written by volunteers. A few places are given to two cars in the same race, and are used as they stand.
- Seasons before 2003 are left out, because their pages list points instead of places.

## Next steps

Compare lap times instead of finishing places, which would show much smaller gaps. That is not possible yet: Supercars' [website terms](https://www.supercars.com/supercars-digital-properties-terms-of-use-and-conditions) allow copying for personal use only, and no openly licensed timing was found. It would need Supercars' permission.

## Sources

- Wikipedia, [Supercars Championship](https://en.wikipedia.org/wiki/Supercars_Championship) season pages: finishing places, teams and makes.
- Motorsport.com, [2019 cuts to the Mustang](https://au.motorsport.com/v8supercars/news/supercars-mustang-parity-aero-changes/4374335/), and Speedcafe, [2023 changes](https://speedcafe.com/supercars-announces-mustang-aero-changes-after-parity-review/).
- Supercars, [Triple Eight's move to Ford for 2026](https://supercars.com/news/triple-eight-ford-supercars-2026-partnership-red-bull-ampol-gen3-deal-news).
- Speedcafe, [how parity reviews work](https://speedcafe.com/supercars-news-2025-new-parity-review-system-update-explained-2026-ford-mustang-chevrolet-camaro-toyota-supra/).

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads 24 pages slowly, to respect Wikipedia's limits. Later runs use the saved copies. The model is in [`src/racelab/parity.py`](../../src/racelab/parity.py) and the page reader in [`src/racelab/supercars.py`](../../src/racelab/supercars.py).

Data: the season pages of the [Supercars Championship on Wikipedia](https://en.wikipedia.org/wiki/Supercars_Championship), by their contributors, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The places were turned into scores and estimates, and the tables in `results/` are shared under the same licence. This project is not associated with Supercars or any team.
