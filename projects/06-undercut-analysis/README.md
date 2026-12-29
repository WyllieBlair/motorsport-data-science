# Pit stop and undercut analysis

**Question:** when does an undercut work, and what is it worth?

**Answer:** stopping one lap before a rival gains about 1.0 second, and every further lap the rival waits adds about 1.3 seconds. So an undercut usually needs a gap of under a second, or a rival who is slow to answer.

![Seconds gained by stopping first, against the laps the rival waited](../../docs/assets/undercut-gain.png)

## What it is worth

The chance that the car behind comes out ahead, from 2023 and 2024 races:

| Gap before the stop | Rival answers 1 lap later | 2 laps later | 3 laps later |
|---|---|---|---|
| 0.5 s | 56% | 72% | 81% |
| 1.0 s | 49% | 66% | 79% |
| 2.0 s | 35% | 53% | 70% |
| 3.0 s | 25% | 41% | 57% |

These chances include slow stops, by either car.

Staying out longer did not pay on average. When the car ahead stopped first, it also gained time on the car behind, by 1.1 seconds if the answer came a lap later.

## Does it hold up?

The model was fitted on 2023 and 2024, then tested on 220 exchanges from 2025 and 2026.

| Average error in the seconds gained | 2025 | 2026 | Both |
|---|---|---|---|
| This model | 2.58 | 2.01 | 2.33 |
| One average for every exchange | 2.82 | 2.50 | 2.68 |
| One average per circuit | 3.07 | 2.59 | 2.87 |

The model beat the circuit average by 0.5 seconds (95% interval 0.1 to 1.0). For whether an undercut worked, its Brier score, where lower is better, was 0.210. Always giving the past success rate scored 0.248.

![How often undercuts worked, against the model's chance, by gap](../../docs/assets/undercut-success.png)

It was too hopeful for gaps over two seconds: it gave those tries 37%, and 24% worked.

## Method

1. **Find exchanges:** two cars within 3.5 seconds, where one stops and the other answers one to five laps later. Both must be on dry tyres, with green flags throughout.
2. **Measure the gain:** compare the gap on the lap before the first stop with the gap after the second car's out lap.
3. **Take out the stops:** subtract the difference in pit lane time, so a slow stop does not look like a failed undercut.
4. **Fit:** a straight line in the laps the rival waited, using a method that limits the pull of odd races.

Tyre age, tyre compound, traffic at the pit exit and the circuit were all tried on 2023 and 2024 races. None made the predictions better on races left out, so the model does without them.

## Limits

- **Not a fair sample:** teams choose when to stop. Tyre age probably does matter, but teams with worn tyres do not wait around to be measured.
- **The wait is known only afterwards:** the chances say "if they answer in one lap", which the team stopping first cannot be sure of.
- **Large scatter:** one exchange is typically 1.6 seconds away from the prediction. Traffic, mistakes and tyre warm-up are all in there.
- **Pit lane time covers penalties too:** a five-second penalty served at a stop counts as a slow stop.
- **Left out:** six early 2023 races with no pit lane times, and stops where a car lost over ten seconds on track, which suggests damage or a puncture.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python ../14-pit-wall-dashboard/fetch.py
python run.py
```

The first command downloads four seasons, which takes about 20 minutes. Every exchange is in [`results/exchanges.csv`](results/exchanges.csv), and the method is in [`src/racelab/undercut.py`](../../src/racelab/undercut.py). Timing data comes from [OpenF1](https://openf1.org).
