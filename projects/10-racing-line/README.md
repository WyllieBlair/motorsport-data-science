# Racing line optimisation

**Question:** how do the shortest, smoothest and fastest lines differ?

**Answer:** in a simple car model, the shortest line is by far the slowest of the three, 15.4 seconds a lap behind the fastest on average. The smoothest line looks much like the fastest but gives away 2.7 seconds. The fastest line also explains the speed of real pole laps best, though only narrowly.

[Follow the lines round 12 circuits on the interactive map](../../docs/racing-line/index.html).

![The three lines through a pair of corners at the Hungaroring, with their place across the track and speed](../../docs/assets/racing-line.png)

This is where the fastest line gains most on the smoothest at the Hungaroring. It swings back across the track between the two corners, so it can take the second one in a wider arc. The gain is large because downforce grows with speed: a slightly gentler bend allows more speed, which brings more grip, which allows more speed again.

## Why it matters

The path through a corner decides how fast a car can go. Racing drivers learn it by feel, and this project works it out from the shape of the track.

## Results

![Seconds a lap slower than the fastest line, at 12 circuits](../../docs/assets/racing-line-losses.png)

| Line | What it minimises | Average time lost | Range | Length against the fastest |
|---|---|---|---|---|
| Shortest | Distance | 15.4 s | 7.8 to 24.4 s | 63 m shorter |
| Smoothest | Total curvature | 2.7 s | 0.9 to 4.2 s | 8 m shorter |
| Fastest | Lap time | 0 | | |

- **Distance is cheap and corner speed is not.** Saving 63 metres is worth about a second at racing speed, and the tighter corners cost far more than that.
- **Small moves matter.** The fastest and smoothest lines are on average only 0.6 to 3.2 metres apart. The smoothest line treats every corner alike, while the fastest gives up curvature where it costs least.

## Which line do real cars follow?

Lines cannot be compared directly, because positions in the public feed and the drawn circuits disagree by a few metres. Speed can. For each kind of line, the car, with its limit on changing direction, was fitted again and used to predict the pole lap at a circuit it had not seen.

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
3. **Fastest:** measure how lap time changes as each point of the line moves, take a step, and repeat. Lap times come from the car in the [lap time simulation](../09-lap-time-simulation). The search starts from three different lines, joins the best stretches of each, and searches once more.

### Limiting how quickly the car changes direction

A single point can switch from a left turn to a right turn at once, and a real car cannot. The car here can only gain or lose turning speed at a limited rate. That limit was fitted to the real pole laps along with the rest of the car, and came out at 1.7 radians per second squared.

With it, the average gap between the smoothest and fastest lines fell from 3.0 to 2.7 seconds, and the shortest line fell further behind, from 13.7 to 15.4, because it flicks from one inside edge to the next. The limit did not predict real laps noticeably better: the speed error of the fastest line stayed at 11.3 km/h. It makes the lines more realistic, but the data cannot prove it.

### When the search cheated

The first search cheated. It wove from side to side in ways too quick for the car model to notice, and gained over three seconds that vanished when the line was checked more finely. The search now pays a penalty for weaving, and the gain remains when checked that way.

## Checks

- **Known answer:** on an oval, the shortest line found has the length that geometry says it should.
- **Published lines:** the smoothest line was typically within 0.6 metres of the published one at ten of the 12 circuits. At Mexico City and Shanghai it was 1.3 and 2.2 metres away, with nearly the same total curvature, so there seem to be several equally smooth lines.

## Limits

- **Good, not perfect:** the three searches finished up to 0.9 seconds apart at 11 circuits and 2.3 at Austin. Joining them gained up to 0.6 seconds more, so a slightly faster line may still exist.
- **Edges are strict:** real drivers use kerbs and run-off, and the widths were measured from satellite images.
- **The car is simple:** it has no suspension or weight transfer, and small changes of line have a large effect in fast corners, so the gaps between lines are probably exaggerated.
- **Flat circuits:** kerbs, bumps, camber and hills are not in the data.

## Next steps

Let the car use the kerbs, where real drivers gain some of their time. No open data source used here says how wide each one is, so this would need measuring from satellite images.

## Reproduce it

Run the [lap time simulation](../09-lap-time-simulation) first, then from this folder:

```bash
python run.py
```

It takes about ten minutes on four cores. Times for every circuit are in [`results/lines.csv`](results/lines.csv), the car is in [`results/car.csv`](results/car.csv), and the method is in [`src/racelab/lines.py`](../../src/racelab/lines.py).
