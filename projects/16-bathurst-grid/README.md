# Bathurst 1000 starting place

**Question:** how much does the starting place matter in the Bathurst 1000?

**Answer:** it says a lot about who will win, but mostly because quick cars start at the front. In the 28 races from 1999 to 2026, pole won six times and the first ten places on the grid won 23. Once qualifying time is known, the starting place adds little that can be measured. Upsets are real: four of the last 13 races were won from 15th or lower.

![Starting place of the first three finishers in each race](../../docs/assets/bathurst-grid.png)

## Why it matters

The Bathurst 1000 is Australia's biggest race: 161 laps of Mount Panorama, usually over six hours, with two drivers sharing each car. Teams must choose how much practice to spend on one fast qualifying lap, and how much on a car that lasts the day. That depends on what a good starting place is worth.

## Results

| Starting place | Starts | Wins | On the podium | In the top ten | Finished |
|---|---|---|---|---|---|
| Pole | 28 | 6 | 43% | 54% | 82% |
| 2 to 5 | 111 | 10 | 28% | 63% | 84% |
| 6 to 10 | 141 | 7 | 15% | 54% | 79% |
| 11 to 15 | 140 | 2 | 7% | 35% | 71% |
| 16 to 20 | 138 | 2 | 4% | 28% | 75% |
| 21 or lower | 314 | 1 | 1% | 10% | 60% |

- **The front helps, but gives no guarantee.** Pole missed the top ten in almost half the races.
- **The upsets came close together.** Chaz Mostert and Paul Morris won from 25th in 2014, Craig Lowndes and Steven Richards from 15th in 2015, and Will Davison and Jonathon Webb from 17th in 2016. Matt Payne and Garth Tander won from 18th in 2025.
- **There is no clear change over time.** The chance of winning from pole in a field of 26, by period:

| Races | Chance from pole | 95% range |
|---|---|---|
| 1999 to 2008 | 24% | 17% to 34% |
| 2009 to 2017 | 19% | 7% to 37% |
| 2018 to 2026 | 32% | 16% to 51% |
| 1999 to 2026 | 24% | 17% to 33% |

Every winner is in [`winners.csv`](results/winners.csv).

**Is it the place or the speed?** The two can be pulled apart, because a car's place does not always match its qualifying time. In most years a one-lap shootout reorders the front of the grid, and penalties move cars back.

| What the model knows | Log loss for the winner (lower is better) |
|---|---|
| Nothing: every car equal | 3.41 |
| Starting place | 2.80 |
| Qualifying time | 2.57 |
| Both | 2.58 |

- **Speed seems to matter most.** A car 0.1% quicker in qualifying, about 0.13 seconds a lap, is 17% likelier to win than one starting beside it (95% range 12% to 25%).
- **The place itself may still help.** Between two cars with the same qualifying time, pole is 2.2 times as likely to win as tenth, but the range runs from 0.8 to 4.5, so there may be no benefit at all.
- For a team, this suggests that a quick car matters more than a perfect qualifying lap.

## Method

1. **Read the results.** Wikipedia has a page for each race with every car's starting and finishing place. This gives 872 starts in 28 races.
2. **Fit one number**, the pull of the starting place. The model draws the winner from the cars on the grid, with chances that fall as the starting place grows, then draws second and third from the cars left (a Plackett-Luce model). It is fitted to the podium only, because lower places depend more on surviving than on speed.
3. **Find the range** by refitting to 4,000 random selections of whole races.

4. **Add speed.** Each car's qualifying time, in percent off the fastest, goes into the same model beside the starting place. Cars over 3% off the pace, or with no time, count as 3%, because those are crashes, rain or damage.

Nine cars sent to the back or the pit lane without a grid place share the place behind the last car.

## How it was tested

- **Races it had not seen.** Each race was left out in turn and its winner predicted from the other 27. The model did better than giving every car an equal chance in 22 of 28 races. Its average log loss was 2.80 against 3.41, an improvement of 0.62 with a margin of 0.36.
- **Starting place against qualifying time.** Judged the same way, qualifying time did better than starting place by 0.23, with a margin of 0.24, so the lead is not quite certain. Using both did no better than time alone.
- **Simulated races** with a known answer. The model recovers the pull of the starting place, including when there is none.

## Limits

- **One lap is not race speed.** Qualifying time is one driver on fresh tyres, and the race is two drivers over 161 laps.
- **28 races is a small sample**, so the ranges are wide and a change over time could be missed.
- **Fields have shrunk**, from 55 cars in 1999 to about 26 now. Most of the lowest starting places come from the early races, which had many smaller teams.
- **Weather and safety cars are not modelled.** Both can bring the back of the field into play.
- Wikipedia is written by volunteers, and a few starting places are missing or repeated.

## Next steps

Use race lap times to measure each car's true race speed. That is not possible yet, because no openly licensed lap timing was found for Supercars.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads 28 pages slowly, to respect Wikipedia's limits. The model is in [`src/racelab/startplace.py`](../../src/racelab/startplace.py) and the page reader in [`src/racelab/supercars.py`](../../src/racelab/supercars.py).

Data: the page for each [Bathurst 1000 on Wikipedia](https://en.wikipedia.org/wiki/Bathurst_1000), by their contributors, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The tables in `results/` are summaries of it, shared under the same licence. This project is not associated with Supercars or any team.
