# Pit stop and undercut analysis

_The full notes for one part of [Race strategy control room](../README.md)._

**Question:** when does stopping before a rival (an undercut) work, and what is it worth?

**Answer:** stopping one lap before a rival gains about 1.0 second, and every further lap the rival waits adds about 1.3 seconds. So an undercut usually needs a gap of about a second, or a rival who is slow to answer.

![Seconds gained by stopping first, against the laps the rival waited](../../../docs/assets/undercut-gain.png)

## Why it matters

Passing on track is hard, so teams try to pass in the pits. A car on fresh tyres can gain enough while its rival stays out to be in front once both have stopped.

## What it is worth

The chance that the car behind comes out ahead, from 2023 and 2024 races:

| Gap before the stop | Before the rival answers | If it answers 1 lap later | 2 laps later | 3 laps later |
|---|---|---|---|---|
| 0.5 s | 85% | 75% | 84% | 90% |
| 1.0 s | 75% | 62% | 73% | 83% |
| 2.0 s | 46% | 32% | 45% | 58% |
| 3.0 s | 19% | 12% | 19% | 29% |

The first column is what a team can know when it decides. It assumes only that the rival stops within five laps. Just over half of rivals answered on the next lap.

These chances come from real attempts, so they include slow stops by either car. A time penalty is served at the next stop, so add it to the gap: of ten undercuts with a penalty to serve, one worked.

Staying out longer did not pay on average. When the car ahead stopped first, it also gained time on the car behind, by 1.1 seconds if the answer came a lap later.

## The car dynamics: why not just overtake?

A car close behind another drives through disturbed air, which presses it down less. F1 [expected its 2022 cars](https://www.formula1.com/en/latest/article/10-things-you-need-to-know-about-the-all-new-2022-f1-car.4OLg8DrXyzHzdoGrbqp6ye) to lose about 4% of their downforce 20 metres behind another car, and 18% at 10 metres. In the [lap time simulation](../../09-what-makes-a-lap-fast/lap-time-simulation), 4% less downforce costs 0.4 to 0.8 seconds a lap, depending on the circuit. That is a rough figure, because a car only follows that closely for part of a lap.

So a quicker car can get stuck, and sliding around behind another car also works its tyres harder. Stopping first swaps that for clear air and fresh rubber.

## Does it hold up?

The model was fitted on 2023 and 2024, then tested on 220 exchanges from 2025 and 2026.

| Average error in the seconds gained | 2025 | 2026 | Both |
|---|---|---|---|
| This model | 2.58 | 2.01 | 2.33 |
| One average for every exchange | 2.82 | 2.50 | 2.68 |
| One average per circuit | 3.07 | 2.59 | 2.87 |

The model beat the circuit average by 0.5 seconds (95% interval 0.1 to 1.0). For whether an undercut worked, its Brier score, where lower is better, was 0.179 once the rival's answer was known, and 0.201 before it. Always giving the past success rate scored 0.248.

![How often undercuts worked, against the model's chance, by gap](../../../docs/assets/undercut-success.png)

The chances were improved twice after the first test, as described under [Problems I ran into](#problems-i-ran-into). Both changes also helped on 2023 and 2024 races left out of the fit, but the later seasons had been seen by then, so this is not a fully independent test.

## Method

1. **Find exchanges:** two cars within 3.5 seconds, where one stops and the other answers one to five laps later. Both must be on dry tyres, with green flags throughout.
2. **Measure the gain:** compare the gap on the lap before the first stop with the gap after the second car's out lap.
3. **Take out the stops:** subtract the difference in pit lane time, so a slow stop does not look like a failed undercut.
4. **Find penalties:** race control announces each time penalty, and the driver serves it at the next stop. On 2023 to 2026 races, stops with a five-second penalty took about six seconds longer than usual.
5. **Fit the gain:** a straight line in the laps the rival waited, using a method that limits the pull of odd races.
6. **Fit the chance:** a logistic regression on the gap and the wait, from undercut attempts without a penalty. A second one uses the gap alone, for before the rival answers.

The rival's tyre age did not sharpen the chance before the answer either. Tyre age, tyre compound, traffic at the pit exit and the circuit were all tried on 2023 and 2024 races. None made the predictions better on races left out, so the model does without them.

## How I built it

1. **Define a fair comparison.** The key step was deciding which pairs of stops count. Both cars must be close, on dry tyres and under green throughout, or the gain says more about luck than about tyres.
2. **Compare line crossings.** The gain comes from when each car crossed the line, before the first stop and after the second. That needs no model of the race in between.
3. **Keep it simple.** Every extra input had to improve predictions on races left out. None did, so the gain is one straight line that a strategist could do in their head.
4. **Share the result.** The fitted numbers are saved to a small file, and the pit wall dashboard reads them from there.

## Problems I ran into

### The model was too hopeful about big gaps

The first version worked out the chance of success from the average gain and its scatter. For gaps over two seconds it said 37%, when only 24% worked. The gain was right but the shortcut from gain to chance was not. I replaced it with a second model, fitted directly to whether each attempt worked.

### Penalties looked like slow stops

A driver with a five-second penalty serves it at the next stop. The timing data shows only a long stop, so the undercut looked like a failure of tyres or crew. I read the penalties from race control's messages and matched each one to the stop where it was served. Stops with a five-second penalty turned out to be about six seconds longer, which suggests the matching works. Counting them lowered the Brier score from 0.201 to 0.179.

### It needed to know the future

The first chances all depended on when the rival would answer, which a team cannot know when it makes the call. I added a second chance that uses only the gap. It is less accurate, at 0.201 against 0.179, but it is the one that can be used at the time.

## Limits

- **Not a fair sample:** teams choose when to stop. Tyre age probably does matter, but teams with worn tyres do not wait around to be measured.
- **Large scatter:** one exchange is typically 1.6 seconds away from the prediction. Traffic, mistakes and tyre warm-up are all in there.
- **Some rivals never answer:** the chances leave out rivals that stay out for more than five laps, because later events decide those.
- **Left out:** six early 2023 races with no pit lane times, and stops where a car lost over ten seconds on track, which suggests damage or a puncture.

## Next steps

- **Done:** penalties are now told apart from slow stops, and there is a chance for before the rival answers.
- **Not possible with this data:** a fair test of tyre age. Teams would have to stop at random, and nobody races like that.
- **Still open:** the six early 2023 races. OpenF1 has no pit lane times for them.

## Reproduce it

Install the repo as described in the [main README](../../../README.md), then from this folder:

```bash
python ../pit-wall/fetch.py
python run.py
```

The first command downloads four seasons, which takes about 20 minutes. Every exchange is in [`results/exchanges.csv`](results/exchanges.csv), and the method is in [`src/racelab/undercut.py`](../../../src/racelab/undercut.py). Timing data comes from [OpenF1](https://openf1.org).
