# Race strategy simulator

**Question:** which pit stop plan gives a driver the best range of finishing positions?

**Answer:** in 18 races from 2025 and 2026, the simulator chose the usual number of stops in 12, but predicted the finishing order no better than the starting grid. Two additions meant to improve it, a late drop in tyre grip and overtaking measured at each circuit, did not make its predicted order more accurate.

![Three pit plans compared for one driver](../../docs/assets/strategy-simulator.png)

[Try the interactive version](../../docs/simulator/index.html).

## Why it matters

A team must choose when to stop and which tyres to use without knowing how the race will unfold. Simulating many races shows the likely range of results for each plan, not just one guess.

## Method

1. **Learn from past races.** Tyre wear comes from the [tyre degradation model](../04-tyre-degradation), fitted to every earlier race at the same circuit since 2023. Pit loss and lap-to-lap variation come from those races too. Safety car and retirement rates are pooled over all ten circuits.
2. **Add qualifying.** The grid is the starting order. Qualifying gaps set each driver's race pace, scaled by how the two were related in past races, with the leftover spread kept as uncertainty.
3. **Simulate.** The whole field runs lap by lap, 1,000 times per plan. A car that catches another must pass it or follow, and the chance depends on how much quicker it is. Under a safety car the field closes up, stops cost less and cars due to stop soon come in.
4. **Compare plans.** Candidates are the quickest one, two and three-stop plans in clean air. Each is run with the same random seed, so luck affects them alike.

## What was tried

The first version learned from the previous year only. It treated tyre wear as steady and used one overtaking difficulty for every circuit. Three changes were added one at a time:

- **All past seasons:** learn from every season since 2023. This fixes races such as Jeddah 2024, where nearly everyone stopped on the same lap and wear could not be separated from fuel burn.
- **Late drop:** in the last five laps before a stop, tyres lose about 0.03 seconds a lap more than their steady trend. The drop starts six laps before the typical stopping age for that tyre and circuit. This probably understates it, because teams stop before the worst of it.
- **Measured overtaking:** how much quicker a car must be for an even chance of passing within a lap. It comes from the laps in 2023 and 2024 when a car had the pace to catch the one ahead. The Hungaroring was hardest at 1.8 seconds, and Catalunya easiest at 1.2.

## Backtest

The two additions were designed on 2023 and 2024 races, then fixed before any 2025 result was downloaded. Average places out, among the cars that finished:

| Version | 2024 (seen, 10 races) | 2025 (unseen, 10 races) | 2026 (unseen, 8 races) |
|---|---|---|---|
| First version | 2.19 | 2.09 | 1.81 |
| + all past seasons | same | **2.03** | **1.79** |
| + late drop | 2.25 | 2.06 | 1.78 |
| + measured overtaking | 2.26 | 2.29 | 1.85 |
| Starting grid | 2.39 | 1.95 | 1.95 |

Races with the usual number of stops:

| Version | 2024 | 2025 | 2026 | Unseen total |
|---|---|---|---|---|
| First version | 7 of 10 | 7 of 10 | 4 of 8 | 11 of 18 |
| + all past seasons | same | **8 of 10** | **4 of 8** | **12 of 18** |
| + late drop | 7 of 10 | 7 of 10 | 5 of 8 | 12 of 18 |
| + measured overtaking | 7 of 10 | 7 of 10 | 6 of 8 | 13 of 18 |
| Same as the previous year | 6 of 10 | 6 of 10 | 4 of 8 | 10 of 18 |

- **Late drop:** made no clear difference to the order or the stops.
- **Measured overtaking:** made the order worse, by 0.16 places across the 18 unseen races (95% interval 0.06 to 0.27). Its one extra correct stop count is too small a gain to rely on.
- **All past seasons:** slightly better than the first version, but the gain of 0.04 places could be chance.
- **Ranges:** the 80% ranges held the real result 92% of the time, so the simulator is less certain than it should be.

The interactive page uses the bold version. It was chosen after seeing 2025, so 2026 is its only fair test.

## Why better overtaking did not help

The measured values make the amount of overtaking more realistic. In 2025 there were 34 on-track passes per race on average. The simulator gave 42 with measured overtaking and 14 with one value.

The likely reason the order still got worse is that race pace, estimated from qualifying, is uncertain. When passing is easier, errors in pace turn into wrong positions. When it is harder, cars stay near their grid places, which are a good guide. This explanation came after seeing the results and has not been tested.

## Limits

- **No gain on the grid:** the predicted order is level with the starting order over the unseen races.
- **New cars in 2026:** the rules changed, so tyre wear learned from 2023 to 2025 may not carry over.
- **Missing races:** OpenF1 has no 2026 timing for Sakhir or Jeddah.
- **Assumed, not measured:** a safety car lasts four laps and halves the cost of a stop.
- **Left out:** weather, red flags, virtual safety cars, team orders and penalties.
- **Year to year:** the tyre compounds brought to a circuit can change between seasons.
- **Changed since the first report:** tyre changes under a red flag no longer count as stops. That makes Suzuka 2024 a correct call, so the first version now scores seven in 2024, not six.

## Next steps

Better race pace matters most: practice long runs and results from earlier in the season could replace qualifying alone. Measured overtaking is worth testing again once pace improves.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
python check_overtaking.py
```

The first run downloads the data, and the whole backtest takes about 15 minutes. Use `--target 2025` to run one season. To see the interactive page locally, run this from the main folder and open `http://localhost:8000/simulator/`:

```bash
python -m http.server -d docs
```

The simulator is in [`src/racelab/strategy.py`](../../src/racelab/strategy.py), overtaking in [`src/racelab/overtaking.py`](../../src/racelab/overtaking.py), and [`prerace.py`](prerace.py) builds the inputs. Full tables are in [`results`](results).
