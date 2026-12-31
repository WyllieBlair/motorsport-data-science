# Pit stop prediction with machine learning

**Question:** can machine learning see a rival's pit stop coming?

**Answer:** often enough to be useful. When it warned that a car would stop within three laps, it was right 34% of the time on 2025 and 2026 races it had never seen. A rule based on tyre age was right 19% of the time with the same number of warnings, and guessing would manage 8%.

![The chance of a pit stop for every car on every lap of the 2026 Mexico City Grand Prix, with the real stops marked](../../docs/assets/pit-stop-prediction.png)

Each row is a car, and darker means a stop looks more likely. This race was picked by a rule, not for looking good: the model's gain over the tyre age rule was the middle one of all 44 test races. The gap after lap 42 is a red flag, when tyres can be changed for free.

## Why it matters

An [undercut](../23-control-room/README.md#what-is-stopping-first-worth) works only if you stop before your rival does. Teams therefore spend much of a race guessing when the cars around them will come in. The answer depends on many things at once, such as tyres, gaps, laps left and what everyone else has just done. That mix is where machine learning should beat a simple rule, so it was worth testing whether it does.

## Does it beat simpler methods?

Yes, and by more than luck. Every method was tested on the same 47,509 laps from 44 races:

![Share of warnings that were right for four methods](../../docs/assets/pit-stop-prediction-scores.png)

| Method | Warnings right, 2025 | Warnings right, 2026 | Log loss, both |
|---|---|---|---|
| Tyre age rule | 21% | 18% | 0.268 |
| Simple regression | 29% | 22% | 0.267 |
| Regression, all inputs | 32% | 28% | 0.259 |
| **Machine learning** | **37%** | **32%** | **0.234** |

- **Tyre age rule:** how often cars stopped at that tyre age, on that compound, in past races.
- **Simple regression:** adds laps left, stops made and safety cars.
- **Regression, all inputs:** sees everything the machine learning model sees, but can only add the effects up.

Machine learning had the better log loss than the tyre age rule in 40 of the 44 races, and than the regression with all inputs in 39. So both parts helped: better information took the warnings from 19% right to 30%, and learning how the pieces combine took them to 34%.

**Two cars close together.** When only one of two cars within 3.5 seconds stopped in the next three laps, the model picked the right one 77% of the time. The tyre age rule managed 68%, and the simple regression 73%.

## What does it look at?

I trained it again without each group of inputs, on 2023 and 2024 races, to see which it missed most:

| Left out | Log loss gets worse by |
|---|---|
| Own tyres: age, compound, changes so far | 0.013 |
| Laps left | 0.007 |
| Rivals' stops: who has just come in | 0.006 |
| Cars nearby: gaps, and places a stop would cost | 0.002 |
| Pace | 0.002 |
| Safety car | 0.000 |

The car's own tyres matter most, but what rivals have just done matters nearly as much as the laps left. Pit stops spread: once one car comes in, others follow.

## Method

1. **Freeze each moment.** Every time a car finishes a lap, record what its rivals could know: tyres, gaps, recent stops, pace and laps left. A test changes the rest of the race and checks that the inputs stay the same.
2. **Label it.** Did the car change tyres on one of its next three laps?
3. **Learn.** The model averages two kinds of machine learning. One is boosted decision trees, which split laps into ever finer groups. The other is a small neural network.
4. **Test on later seasons.** 2025 was predicted from 2023 and 2024, and 2026 from the three seasons before it.

## How fair is the test?

Every setting was chosen on 2023 and 2024, and saved before any 2025 or 2026 race was scored.

The stop records then needed correcting twice, as described under [Problems I ran into](#problems-i-ran-into). Each time I ran the test again with the same settings. The first published version of this page said 36% against 16%. With every fix in place it is 34% against 19%, a smaller lead but a clear one.

## How I built it

1. **Choose a useful question.** "On which lap will they stop?" is nearly impossible to answer. "Within three laps?" is soon enough to act on.
2. **Set the simple rule first.** Before any machine learning, I wrote the tyre age rule it had to beat. A plain regression with the same inputs then shows how much comes from the method and how much from the information.
3. **Build inputs a pit wall could see,** in groups, so that each group could be taken away to measure its worth.
4. **Average two different learners.** Trees and a neural network make different mistakes. Each is trained five times from different starting points, which evens out luck in the training.
5. **Lock it, then test.** The inputs, settings and test plan were saved in the repository before any 2025 or 2026 race was scored.

## Problems I ran into

### Stops that never happened

When I first ran the test on 2025 and 2026, some races had every car stopping at once. The source records a new stop whenever a car drives through the pit lane, even if the whole field is sent through behind the safety car. It also words red flags differently in 2026, so free tyre changes were counted. I now count a stop only when the tyres really change.

### Then I missed real ones

That fix went too far. At Montreal, Melbourne and Monaco the garages are past the finish line, so new tyres are listed a lap before the pit visit. The two no longer matched, and nearly every car there looked as if it never stopped. I had already published the result. I corrected the shared code that reads stops, ran the test again and replaced the numbers, which made the lead smaller. I now compare the labels with the number of tyre changes in every race before trusting a score.

### An obvious clue that did not help

When cars stopped at the same circuit in another season sounds like a useful clue. Adding it helped in one year and hurt in the other. That is no clear gain, so it is left out.

## Limits

- **Most warnings are still wrong.** Teams hide their plans, and a stop two laps later than expected counts as a miss.
- **Too sure of itself at the top.** When it said 40% to 60%, cars stopped 39% of the time. Above 60%, they stopped 56% of the time.
- **Surprises stay surprises.** It cannot foresee a safety car. It did worse than the simple rule at Silverstone in 2026, where many cars stopped in the last few laps, and slightly worse at Melbourne in 2026 and at Monaco and Catalunya in 2025.
- **Dry races only.** Eight races with more than 5% of laps on wet tyres are left out, three of them from the test seasons.
- **Some tyre records are missing:** in a few races, above all Kuala Lumpur in 2026, a stop is known but the new tyres are not, so the tyre age the model sees afterwards is wrong.

## Does it help run a race?

I gave these chances to the [strategy control room](../23-control-room/README.md#would-knowing-when-rivals-stop-help), which had been guessing stops from its tyre model. It then said 12% of cars would stop within three laps, not 21%, when 10% did. Its forecast of the finishing order did not improve. Knowing a stop is coming is useful for the next few laps, not for the flag.

## Next steps

- Use these chances in the [pit wall dashboard](../23-control-room/README.md#where-would-a-stop-put-the-car), which has a simpler guess at whether a rival will stop.
- Correct the overconfidence, and check that on 2027 races, since 2025 and 2026 have now been used.

## Sources

- [OpenF1](https://openf1.org/docs): timing, tyres and car data, sampled about 3.7 times a second, from 2023 on.
- Heilmeier and others, [Virtual Strategy Engineer](https://www.mdpi.com/2076-3417/10/21/7805) (2020): neural networks that make pit stop decisions, trained on F1 timing data.
- [scikit-learn](https://scikit-learn.org/stable/modules/ensemble.html): the boosted trees and the neural network.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python ../23-control-room/pit-wall/fetch.py
python run.py
```

The first command downloads four seasons, which takes about 25 minutes. The second takes about a minute. `python run.py --develop` repeats the comparison on 2023 and 2024 only. Full tables are in [`results`](results), and the model is in [`src/racelab/stops.py`](../../src/racelab/stops.py). Timing data comes from [OpenF1](https://openf1.org) ([CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)).
