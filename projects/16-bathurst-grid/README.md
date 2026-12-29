# Bathurst 1000 starting place

**Question:** how much does the starting place matter in the Bathurst 1000?

**Answer:** a lot, but it does not settle the race. In the 28 races from 1999 to 2026, pole won six times and the first ten places on the grid won 23. In a field of 26, the model gives pole a 24% chance of winning, against 5% from fifth and about 1% from 20th. Upsets are real: four of the last 13 races were won from 15th or lower.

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

## Method

1. **Read the results.** Wikipedia has a page for each race with every car's starting and finishing place. This gives 872 starts in 28 races.
2. **Fit one number**, the pull of the starting place. The model draws the winner from the cars on the grid, with chances that fall as the starting place grows, then draws second and third from the cars left (a Plackett-Luce model). It is fitted to the podium only, because lower places depend more on surviving than on speed.
3. **Find the range** by refitting to 4,000 random selections of whole races.

Nine cars sent to the back or the pit lane without a grid place share the place behind the last car.

## How it was tested

- **Races it had not seen.** Each race was left out in turn and its winner predicted from the other 27. The model did better than giving every car an equal chance in 22 of 28 races. Its average log loss was 2.80 against 3.41, an improvement of 0.62 with a margin of 0.36.
- **Simulated races** with a known answer. The model recovers the pull of the starting place, including when there is none.

## Limits

- **This is not cause and effect.** Fast cars qualify at the front and would often win from further back. The figures say how well the starting place predicts the result, not what moving a car forward would gain.
- **28 races is a small sample**, so the ranges are wide and a change over time could be missed.
- **Fields have shrunk**, from 55 cars in 1999 to about 26 now. Most of the lowest starting places come from the early races, which had many smaller teams.
- **Weather and safety cars are not modelled.** Both can bring the back of the field into play.
- Wikipedia is written by volunteers, and a few starting places are missing or repeated.

## Next steps

Add each car's qualifying time, to separate a quick car from a good starting place.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads 28 pages slowly, to respect Wikipedia's limits. The model is in [`src/racelab/startplace.py`](../../src/racelab/startplace.py) and the page reader in [`src/racelab/supercars.py`](../../src/racelab/supercars.py).

Data: the page for each [Bathurst 1000 on Wikipedia](https://en.wikipedia.org/wiki/Bathurst_1000), by their contributors, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The tables in `results/` are summaries of it, shared under the same licence. This project is not associated with Supercars or any team.
