# Race strategy simulator

_The full notes for one part of [Race strategy control room](../README.md)._

**Question:** which pit stop plan gives a driver the best range of finishing positions?

**Answer:** the simulator chose the usual number of stops in 27 of 40 races from 2025 and 2026. Adding each driver's recent race pace made its predicted finishing order better, by 0.21 places per car on 22 races it had never been run on. It now predicts the order slightly better than the starting grid does.

![Three pit plans compared for one driver](../../../docs/assets/strategy-simulator.png)

[Try the interactive version](../../../docs/simulator/index.html), or [set the tyre degradation and gaps yourself](../../../docs/stops/index.html) to compare one stop with two.

## Why it matters

A team must choose when to stop and which tyres to use without knowing how the race will unfold. Simulating many races shows the likely range of results for each plan, not just one guess.

## Method

1. **Learn from past races.** Tyre degradation comes from the [tyre degradation model](../../04-tyres-and-race-pace/tyre-wear), fitted to earlier races at the same circuit since 2023. Pit loss and lap-to-lap variation come from those races too. Safety car and retirement rates are pooled over the circuits tested together.
2. **Estimate race pace.** The grid is the starting order. Each driver's race pace combines this weekend's qualifying gap with their average race pace in earlier races of the same season. Race pace is measured as in the [race pace report](../../04-tyres-and-race-pace/race-pace), after removing the effects of tyres, fuel and traffic. The weights come from earlier seasons only.
3. **Simulate.** The whole field runs lap by lap, 1,000 times per plan. A car that catches another must pass it or follow, and the chance depends on how much quicker it is. Under a safety car the field closes up, stops cost less and cars due to stop soon come in.
4. **Compare plans.** Candidates are the quickest one, two and three-stop plans in clean air. Each is run with the same random seed, so luck affects them alike.

## Does recent form help?

Qualifying is one lap on low fuel, so it is a rough guide to race pace. Before building this into the simulator, I tested it on pace alone. Average error in predicting each driver's race pace, as a share of a lap:

| Settings from | Tested on | Qualifying only | With recent form |
|---|---|---|---|
| 2023 | 2024 | 0.41% | 0.26% |
| 2024 | 2023 | 0.40% | 0.28% |

After a few races, form carries most of the weight, up to 80%.

I then fixed the method and ran the simulator on dry 2025 and 2026 races at circuits it had never been run on. Average places out, among the cars that finished:

| Version | 22 new races | 18 races at the usual circuits | Usual number of stops, all 40 |
|---|---|---|---|
| Qualifying only | 2.46 | 1.93 | 27 |
| **With recent form** | **2.25** | **1.75** | **27** |
| Form and measured overtaking | 2.21 | 1.77 | 29 |
| Starting grid | 2.41 | 1.95 | |
| Same stops as the last race there | | | 23 |

- **Against qualifying only:** recent form was better in 17 of the 22 new races and worse in 4. The average gain was 0.21 places (95% interval 0.09 to 0.34).
- **Against the starting grid:** better in 12 of the 22 and worse in 5. The gain was 0.16 places, but the interval (-0.03 to 0.34) includes no gain. Over all 40 races it was 0.17 (0.04 to 0.31).
- **Stops:** the choice of plan did not change, because form changes who is quick, not how tyres degrade.
- **Ranges:** the 80% ranges held the real result 92% of the time, so the simulator is less certain than it should be.

**How fair is this test?** The 22 new races are the fair part. One of them, Monte Carlo 2026, was added after the first run, because I had wrongly thought its two-stop rule still applied. It made recent form look slightly worse. The 18 at the usual circuits had been used to test earlier versions, so treat them as a check. No unseen races are left now, so any further change needs races from 2027 for a fair test.

The interactive page uses the bold version for all 40 races.

## Do practice long runs help?

No. In Friday and Saturday practice, teams run some longer stints at close to race pace. I compared drivers on the same session, tyre and tyre age, then mixed that with qualifying and form. The best mix on earlier seasons gave practice no weight at all, in every season tested. Average error in race pace, as a share of a lap:

| Season | Races | Qualifying and form | Practice only |
|---|---|---|---|
| 2024 | 19 | 0.26% | 0.65% |
| 2025 | 19 | 0.28% | 0.58% |
| 2026 | 17 | 0.38% | 0.94% |

The likely reason is fuel. Teams do not say how much they carry in practice, and it changes lap time by more than most gaps between drivers.

## One stop or two?

The [one-stop or two-stop page](../../../docs/stops/index.html) lets you choose the circuit, the tyre degradation on the day, the lap, the tyres and the gaps to the cars either side. It simulates the rest of the race 1,000 times on each plan. It uses the same lap-by-lap rules as the simulator, but with three cars and the measured overtaking for each circuit.

**Why you set tyre degradation and not track temperature.** The [tyre project](../../04-tyres-and-race-pace/tyre-wear) found no clear effect of track temperature on degradation. Degradation itself does change a lot between races at one circuit, by a typical 0.028 seconds a lap. The page draws each race's degradation from that spread.

I ran the page's own code on 39 of the 40 races, using only what was known before each one:

| | Right call between one stop and more |
|---|---|
| The page | 25 of 39 |
| Always one stop | 24 of 39 |

So as a yes or no answer, it barely beats always saying one stop. What it adds is how sure to be, and what would change the answer.

- **When it favoured one stop strongly** (under a 20% chance for two), 10 of 12 races were one-stops. From 40% to 80%, 9 of 12 took two or more.
- **Knowing the degradation helps a little.** Of the 34 races with a degradation measurement, it called 26 correctly with the degradation measured on the day and 22 without. Always saying one stop gets 20. No team knows that number beforehand.
- **Finish times are rough.** In the 18 races without a safety car or red flag, the projected time was typically 2% out, or nearly two minutes. Both plans share most of that error, so the difference between them is steadier.
- **This is not a fresh test.** These races had already been used to build the simulator.

## What did not help

These were tested on the ten usual circuits, with pace from qualifying only. They were designed on 2023 and 2024, then fixed before any 2025 result was downloaded.

| Version | 2024 (seen, 10 races) | 2025 (10 races) | 2026 (8 races) |
|---|---|---|---|
| First version, learning from the previous year | 2.20 | 2.09 | 1.81 |
| + all past seasons | same | 2.03 | 1.80 |
| + late drop in tyre grip | 2.23 | 2.05 | 1.79 |
| + measured overtaking | 2.26 | 2.27 | 1.86 |
| Starting grid | 2.39 | 1.95 | 1.95 |

- **All past seasons:** kept, because it fixes races such as Jeddah 2024, where nearly everyone stopped on the same lap and degradation could not be separated from fuel burn.
- **Late drop:** tyres lose about 0.03 seconds a lap more than their trend in the last five laps before a stop. Adding this made no clear difference. The [tyre project](../../04-tyres-and-race-pace/tyre-wear) later found much the same slowing in stints that ran to the flag, so it may not be what makes teams stop.
- **Measured overtaking:** how much quicker a car must be for an even chance of passing, at each circuit. The Hungaroring was hardest at 1.8 seconds, and Catalunya easiest at 1.2. It made the order worse by 0.16 places over the 18 unseen races (95% interval 0.06 to 0.27).

**Was poor pace to blame for the overtaking result?** Partly, it seems. Measured overtaking gives a more realistic 42 passes a race, against 34 in reality and 14 with one value for every circuit. With qualifying-only pace, easier passing turned pace errors into wrong positions. With recent form, the harm is gone: the two versions are level over 40 races. It still adds nothing clear, so it stays off.

## How I built it

1. **Simulate the whole field.** Timing one car alone is easy, but a stop that is quicker in clean air can drop a car into traffic. So every car runs, and a quick car can get stuck.
2. **Give every plan the same luck.** Each plan meets the same safety cars and retirements, so the difference between two plans comes from the plans.
3. **Fix the method, then look.** The upgrades were saved in the repository before any 2025 result was downloaded. The commit history shows the order.
4. **Put it on a page.** The results for each race are worked out beforehand for the main page. The one-stop or two-stop page runs its own simulation in the browser, and a test checks that both cost a plan the same way.

## Problems I ran into

### The upgrades made it worse

A late drop in tyre grip and a measured overtaking difficulty were meant to make the simulator more realistic. On ten 2025 races, the version with both was 2.27 places out, against 2.09 for the version it was meant to replace. I left both off, kept the one change that did help, and tested that choice on 2026. The figures are under [What did not help](#what-did-not-help).

### The real weakness was pace

Easier overtaking had hurt because the cars were in the wrong order of speed. One qualifying lap is a rough guide to race pace, so better passing just moved cars to the wrong places faster. Adding each driver's earlier races that season fixed the cause, and made the order better on 22 races the simulator had never seen.

### Everyone stopped on the same lap

At Jeddah in 2024 nearly the whole field stopped together, so tyre degradation could not be separated from fuel. The simulator, which learned from the previous race at each circuit, had nothing usable for the next year. It now fits every earlier race at a circuit together. A race like that one then adds nothing false.

### Stops that were not stops

The simulator is scored against the number of stops teams really made, so a wrong count is a wrong score. The source had three traps:

- It lists trips through the pit lane on the same tyres as stints.
- It adds a false one-lap stint when a race ends behind the safety car.
- From 2026 it words red flags differently, so free tyre changes under four of them had counted as stops.

Fixing the last one changed the real count for Monaco, Zandvoort, Monza and Mexico City. The simulator still gets 27 of 40, but copying the last race rose from 21 to 23, which makes its lead smaller.

## Limits

- **Small gain on the grid:** the starting order is still nearly as good a guide.
- **Early races:** form starts from nothing each season, so the first race relies on qualifying alone.
- **New cars in 2026:** the rules changed, so tyre degradation learned from 2023 to 2025 may not carry over.
- **Races left out:** wet races, circuits with no earlier race to learn from, and Monte Carlo and Lusail in 2025, where special tyre rules set the stops. OpenF1 has no 2026 timing for Sakhir or Jeddah.
- **Fixed values:** a safety car lasts four laps and halves the cost of a stop. I assumed both, then checked them. The 53 safety cars from 2023 to 2026 that came in normally were out for a median of 4 laps, counting the first and last ([`safety-car-length.csv`](results/safety-car-length.csv)). The [pit wall](../pit-wall) learned from 2023 and 2024 that a stop then costs 55% of the usual time, so stopping under a safety car is slightly too cheap here.
- **Left out:** weather, red flags, virtual safety cars, team orders and penalties.
- **Year to year:** the tyre compounds brought to a circuit can change between seasons.
- **What counts as a stop:** tyre changes under a red flag do not. Nor do trips through the pit lane on the same tyres, which OpenF1 also lists as stints.

## Next steps

- Narrow the ranges, which are wider than they need to be.
- Use a separate safety car chance for lap 1, from the [safety car project](../../08-safety-car-probability).
- Test any change on 2027 races, since every earlier one has been used.

## Reproduce it

Install the repo as described in the [main README](../../../README.md), then from this folder:

```bash
python run.py
python check_overtaking.py
python check_practice.py
python stops_model.py
```

The first run downloads the data, and the whole backtest takes about 15 minutes. The practice check downloads every practice session, which takes about 20 minutes more. Use `--target 2025` for one season, and `--circuits other` for the 22 new races and the five from 2024 at those circuits. The last script measures each circuit for the one-stop or two-stop page and tests it, which takes about a minute and needs Node. To see the interactive pages locally, run this from the main folder and open `http://localhost:8000/simulator/` or `http://localhost:8000/stops/`:

```bash
python -m http.server -d docs
```

The simulator is in [`src/racelab/strategy.py`](../../../src/racelab/strategy.py), overtaking in [`src/racelab/overtaking.py`](../../../src/racelab/overtaking.py), recent form in [`src/racelab/form.py`](../../../src/racelab/form.py), and [`prerace.py`](prerace.py) builds the inputs. Full tables are in [`results`](results).
