# Racing line optimisation

**Question:** how do the shortest, smoothest and fastest lines differ?

**Answer:** in a simple car model, the shortest line is by far the slowest of the three, 13.7 seconds a lap behind the fastest on average. The smoothest line looks much like the fastest but gives away 3.0 seconds. The fastest line also explains the speed of real pole laps best, though only narrowly.

![The three lines through a pair of corners at the Hungaroring, with their place across the track and speed](../../docs/assets/racing-line.png)

This is where the fastest line gains most on the smoothest at the Hungaroring. It swings back across the track between the two corners, so it can take the second one in a wider arc. The gain is large because downforce grows with speed: a slightly gentler bend allows more speed, which brings more grip, which allows more speed again.

## Why it matters

The path through a corner decides how fast a car can go. Racing drivers learn it by feel, and this project works it out from the shape of the track.

## Results

![Seconds a lap slower than the fastest line, at 12 circuits](../../docs/assets/racing-line-losses.png)

| Line | What it minimises | Average time lost | Range | Length against the fastest |
|---|---|---|---|---|
| Shortest | Distance | 13.7 s | 7.8 to 22.9 s | 65 m shorter |
| Smoothest | Total curvature | 3.0 s | 1.5 to 4.5 s | 9 m shorter |
| Fastest | Lap time | 0 | | |

- **Distance is cheap and corner speed is not.** Saving 65 metres is worth about a second at racing speed, and the tighter corners cost far more than that.
- **Small moves matter.** The fastest and smoothest lines are on average only 0.7 to 3.2 metres apart. The smoothest line treats every corner alike, while the fastest gives up curvature where it costs least.

## Which line do real cars follow?

Lines cannot be compared directly, because positions in the public feed and the drawn circuits disagree by a few metres. Speed can. For each kind of line, the car was fitted again and used to predict the pole lap at a circuit it had not seen.

| Line | Speed error | Lap time error |
|---|---|---|
| Centre of the track | 19.8 km/h | 2.4% |
| Shortest | 19.9 km/h | 3.3% |
| Smoothest | 12.0 km/h | 1.9% |
| Fastest | 11.3 km/h | 2.0% |

Real cars clearly do not follow the centre or the shortest line. The fastest line matched real speeds slightly better than the smoothest, but lap time could not separate the two, so this is a hint and not proof.

## Method

1. **Track:** centre lines and widths from the [TUM racetrack database](https://github.com/TUMFTM/racetrack-database). Every line keeps one metre, half a car, inside the edges.
2. **Shortest and smoothest:** solved directly, by moving each point across the track until distance or total squared curvature is as low as it can be.
3. **Fastest:** measure how lap time changes as each point of the line moves, take a step, and repeat. Lap times come from the car in the [lap time simulation](../09-lap-time-simulation). The search starts from three different lines and keeps the best.

The first search cheated. It wove from side to side in ways too quick for the car model to notice, and gained over three seconds that vanished when the line was checked more finely. The search now pays a penalty for weaving, and the gain remains when checked that way.

## Checks

- **Known answer:** on an oval, the shortest line found has the length that geometry says it should.
- **Published lines:** the smoothest line was typically within 0.6 metres of the published one at ten of the 12 circuits. At Mexico City and Shanghai it was 1.3 and 2.2 metres away, with nearly the same total curvature, so there seem to be several equally smooth lines.

## Limits

- **Good, not perfect:** the three searches finished up to 0.4 seconds apart at 11 circuits and 1.2 at Austin, so a slightly faster line may exist.
- **Edges are strict:** real drivers use kerbs and run-off, and the widths were measured from satellite images.
- **The car is simple:** a real car cannot change direction as freely as a single point, and small changes of line have a large effect in fast corners, so the gaps between lines are probably exaggerated.
- **Flat circuits:** kerbs, bumps, camber and hills are not in the data.

## Next steps

Draw the lines on an interactive map, and give the car a limit on how quickly it can change direction.

## Reproduce it

Run the [lap time simulation](../09-lap-time-simulation) first, then from this folder:

```bash
python run.py
```

It takes about five minutes on four cores. Times for every circuit are in [`results/lines.csv`](results/lines.csv), and the method is in [`src/racelab/lines.py`](../../src/racelab/lines.py).
