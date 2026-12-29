# Racing line optimisation

**Question:** how do the shortest, smoothest and fastest lines differ?

**Answer:** in a simple car model, the shortest line is by far the slowest of the three, 13 seconds a lap behind the fastest on average. The smoothest line looks almost the same as the fastest but gives away 2.7 seconds. The fastest line is also the one that best explains the speed of real pole laps.

![The three lines through a fast corner at the Hungaroring, with their place across the track and speed](../../docs/assets/racing-line.png)

This is where the fastest line gains most on the smoothest at the Hungaroring. It turns in a few metres later and bends more evenly through the corner. The gain in speed is large because downforce grows with speed: a slightly gentler bend allows more speed, which brings more grip, which allows more speed again.

## Results

![Seconds a lap slower than the fastest line, at nine circuits](../../docs/assets/racing-line-losses.png)

| Line | What it minimises | Average time lost | Range | Length against the fastest |
|---|---|---|---|---|
| Shortest | Distance | 13.3 s | 7.5 to 22.4 s | 65 m shorter |
| Smoothest | Total curvature | 2.7 s | 1.4 to 3.8 s | 8 m shorter |
| Fastest | Lap time | 0 | | |

- **Distance is cheap and corner speed is not.** Saving 65 metres is worth about a second at racing speed, and the tighter corners cost far more than that.
- **Small moves matter.** The fastest and smoothest lines are on average only 0.6 to 3.1 metres apart. The smoothest line treats every corner alike, while the fastest gives up curvature where it costs least.

## Which line do real cars follow?

Lines cannot be compared directly, because positions in the public feed and the drawn circuits disagree by a few metres. Speed can. For each kind of line, the car was fitted again and used to predict the pole lap at a circuit it had not seen.

| Line | Speed error | Lap time error |
|---|---|---|
| Centre of the track | 19.5 km/h | 2.7% |
| Shortest | 19.5 km/h | 3.4% |
| Smoothest | 13.0 km/h | 2.2% |
| Fastest | 11.3 km/h | 2.2% |

The fastest line gave the best match to real speeds, although nothing about real speeds was used to draw it beyond fitting the car. Lap time alone could not separate it from the smoothest.

## Method

1. **Track:** centre lines and widths from the [TUM racetrack database](https://github.com/TUMFTM/racetrack-database). Every line keeps one metre, half a car, inside the edges.
2. **Shortest and smoothest:** solved directly, by moving each point across the track until distance or total squared curvature is as low as it can be.
3. **Fastest:** measure how lap time changes as each point of the line moves, take a step, and repeat. Lap times come from the car in the [lap time simulation](../09-lap-time-simulation). The search starts from three different lines and keeps the best.

The first search cheated. It wove from side to side in ways too quick for the car model to notice, and gained over three seconds that vanished when the line was checked more finely. The search now pays a penalty for weaving, and the gain remains when checked that way.

## Checks

- **Known answer:** on an oval, the shortest line found has the length that geometry says it should.
- **Published lines:** the smoothest line was typically within 0.6 metres of the published one at seven of the nine circuits. At Mexico City and Shanghai it was 1.3 and 2.2 metres away, with nearly the same total curvature, so there seem to be several equally smooth lines.

## Limits

- **Good, not perfect:** the three searches finished up to 0.8 seconds apart, so a slightly faster line may exist.
- **Edges are strict:** real drivers use kerbs and run-off, and the widths were measured from satellite images.
- **The car is simple:** a real car cannot change direction as freely as a single point, and small changes of line have a large effect in fast corners, so the gaps between lines are probably exaggerated.
- **Flat circuits:** kerbs, bumps, camber and hills are not in the data.

## Next steps

Draw the lines on an interactive map, and use the fastest line to improve the lap time simulation.

## Reproduce it

Run the [lap time simulation](../09-lap-time-simulation) first, then from this folder:

```bash
python run.py
```

It takes about five minutes on four cores. Times for every circuit are in [`results/lines.csv`](results/lines.csv), and the method is in [`src/racelab/lines.py`](../../src/racelab/lines.py).
