# Race strategy simulator

**Question:** which pit strategy gives a driver the best range of finishing positions?

**Answer:** tested on ten 2024 races with only pre-race information, the simulator matched the usual number of stops in six. It predicted the finishing order slightly better than the starting grid did, but not by enough to be sure the gain is real.

![Three pit plans compared for one driver](../../docs/assets/strategy-simulator.png)

The interactive version is in [`docs/simulator`](../../docs/simulator/index.html).

## Method

1. **Learn from 2023.** Tyre wear comes from the [tyre degradation model](../04-tyre-degradation), fitted to the 2023 race at the same circuit. Pit loss and lap-to-lap variation come from that race too. Safety car and retirement rates are pooled over all ten 2023 races.
2. **Add qualifying.** The 2024 grid is the starting order. Qualifying gaps set each driver's race pace, scaled by how the two were related in 2023, with the leftover spread kept as uncertainty.
3. **Simulate.** The whole field runs lap by lap, 1,000 times per plan. A car that catches another must pass it or follow, and the chance depends on how much quicker it is. Under a safety car the field closes up, stops cost less and cars due to stop soon come in.
4. **Compare plans.** Candidates are the quickest one, two and three-stop plans in clean air. Each is run with the same random seed, so luck affects them alike.

Overtaking difficulty was set to the value that best fitted the 2023 races. Nothing was adjusted after seeing the 2024 results.

## Backtest

Average places out, among the cars that finished:

| Race | Simulator | Starting grid |
|---|---|---|
| Sakhir | 2.10 | 2.30 |
| Jeddah | 2.22 | 1.78 |
| Suzuka | 1.65 | 1.41 |
| Catalunya | 1.20 | 1.50 |
| Spielberg | 3.20 | 3.20 |
| Hungaroring | 2.74 | 2.63 |
| Monza | 2.00 | 1.89 |
| Austin | 2.00 | 3.79 |
| Mexico City | 1.88 | 1.88 |
| Yas Marina | 2.88 | 3.50 |
| **All races** | **2.19** | **2.39** |

- **Order:** better than the grid in four races, worse in four and level in two. Most of the average gain comes from Austin.
- **Ranges:** the 80% ranges held the real result 92% of the time, so the simulator is less certain than it should be.
- **Stops:** right in six races. In the other four (Suzuka, Catalunya, Hungaroring and Monza) it chose one stop too few. The full list is in [`results/strategy.csv`](results/strategy.csv).

## Limits

- **Too few stops:** wear is treated as linear, so sudden drops in grip, which push teams to stop again, are missed.
- **Overtaking is weakly measured:** the 2023 fit was nearly as good for every value tried, and one value is used for every circuit.
- **Assumed, not measured:** a safety car lasts four laps and halves the cost of a stop.
- **Left out:** weather, red flags, virtual safety cars, team orders and penalties.
- **Tyre changes under a red flag** count as stops in the actual figures.
- **Year to year:** the tyre compounds brought to a circuit, and the cars, can change between seasons.

## Next steps

Model the drop in grip late in a stint, and measure overtaking difficulty for each circuit. Test both on 2025 races, since 2024 has now been seen.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads the data, which takes several minutes. To see the interactive page locally, run this from the main folder and open `http://localhost:8000/simulator/`:

```bash
python -m http.server -d docs
```

The simulator is in [`src/racelab/strategy.py`](../../src/racelab/strategy.py), and [`prerace.py`](prerace.py) builds its inputs.
