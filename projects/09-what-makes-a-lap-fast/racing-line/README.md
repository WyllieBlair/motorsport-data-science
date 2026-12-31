# Racing line optimisation

_The full notes for one part of [What makes a lap fast](../README.md)._

**Question:** how do the shortest, smoothest and fastest lines differ, and do different cars need different lines?

**Answer:** in a simple car model, the shortest line is by far the slowest of the three, 15.4 seconds a lap behind the fastest on average. The smoothest line looks much like the fastest but gives away 2.7 seconds. The fastest line also explains the speed of real pole laps best, though only narrowly. Different cars do need different lines: a Supercar loses 2.5 seconds a lap on average by following the fastest line for an F1 car.

[Follow the lines round 23 circuits, 11 of them Australian, in an F1 car or a Supercar on the interactive map](../../../docs/racing-line/index.html).

![The three lines through a pair of corners at the Hungaroring, with their place across the track and speed](../../../docs/assets/racing-line.png)

This is where the fastest line gains most on the smoothest at the Hungaroring. It swings back across the track between the two corners, so it can take the second one in a wider arc. The gain is large because downforce grows with speed: a slightly gentler bend allows more speed, which brings more grip, which allows more speed again.

## Why it matters

The path through a corner decides how fast a car can go. Racing drivers learn it by feel, and this project works it out from the shape of the track.

## Results

![Seconds a lap slower than the fastest line, at 12 circuits](../../../docs/assets/racing-line-losses.png)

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

## Do different cars need different lines?

Yes. I fitted a second car, a Supercar, and found its fastest line at 23 circuits. Then the two cars swapped lines.

![Seconds a lap each car loses on the other's fastest line, at 23 circuits](../../../docs/assets/racing-line-cars.png)

| Car | Line | Average time lost | Range |
|---|---|---|---|
| Supercar | Fastest for an F1 car | 2.5 s | 0.8 to 6.6 s |
| F1 car | Fastest for a Supercar | 1.5 s | 0.4 to 3.0 s |
| Supercar | Smoothest | 1.7 s | 0.6 to 3.7 s |

- **The lines are close, but the gap costs time.** On average they are 1.9 metres apart, and 8.5 metres at the furthest point of a lap.
- **Copying the F1 line is often worse than ignoring the car.** At 16 of the 23 circuits a Supercar would do better on the smoothest line, which suits no car in particular.
- **The cars differ in what limits them.** The F1 car is lighter, has more grip and gains more as it speeds up, because its downforce is over five times as large in this model.

**Checks on the Supercar:**

- **Lap records:** its laps were 2.9% away from the real Supercars race lap record on average at the 11 Australian circuits, from 5.7% too quick at Sandown to 5.0% too slow at Wanneroo. It was fitted at Bathurst only.
- **Real driving:** in the corners at Bathurst, my own six iRacing laps in a Holden ZB Commodore ran 2.4 metres from the Supercar's line on average and 3.1 from the F1 car's. All six were closer to the Supercar's.
- **Assumptions:** at Bathurst, Sandown and Winton I made the track two metres wider and narrower, and gave the Supercar less and more downforce. It still lost 1.0 to 4.8 seconds on the F1 line, against 1.4 to 4.2 before.

## Method

1. **Track:** centre lines and widths from the [TUM racetrack database](https://github.com/TUMFTM/racetrack-database). Every line keeps one metre, half a car, inside the edges.
2. **Shortest and smoothest:** solved directly, by moving each point across the track until distance or total squared curvature is as low as it can be.
3. **Fastest:** measure how lap time changes as each point of the line moves, take a step, and repeat. Lap times come from the car in the [lap time simulation](../lap-time-simulation). The search starts from three different lines, joins the best stretches of each, and searches once more.

### Australian circuits

The TUM database has none of the circuits below, so [`add_circuits.py`](add_circuits.py) works them out.

- **From my own iRacing laps:** Bathurst, Adelaide, Phillip Island, Sandown, Winton and The Bend. The simulator reports how far round the centre of the track a car is, so cars at the same distance sit on one line straight across it. That is enough to work out the centre. The width comes from how far out any lap went. On three Grand Prix circuits with known widths, this was wrong by 1.2 to 1.7 metres on average.
- **From OpenStreetMap:** Hidden Valley, Queensland Raceway, Symmons Plains, Sydney Motorsport Park and Wanneroo. It has no widths, so 10 metres is assumed, the usual width of the other six.
- **Left out:** Townsville, Surfers Paradise and Albert Park, because the drawings do not form a complete lap.

### The Supercar

It has a mass of 1,450 kg including driver and fuel. Power and drag were fitted to my three quickest laps in the ZB Commodore at Bathurst. Grip, traction and braking were then fitted on the smoothest computed line, much as the F1 car was. The laps could not show how much downforce it has, so that is assumed. They also could not show how quickly it can change direction, so it shares the F1 car's limit. It has no DRS.

### Limiting how quickly the car changes direction

A single point can switch from a left turn to a right turn at once, and a real car cannot. The car here can only gain or lose turning speed at a limited rate. That limit was fitted to the real pole laps along with the rest of the car, and came out at 1.7 radians per second squared.

With it, the average gap between the smoothest and fastest lines fell from 3.0 to 2.7 seconds, and the shortest line fell further behind, from 13.7 to 15.4, because it flicks from one inside edge to the next. The limit did not predict real laps noticeably better: the speed error of the fastest line stayed at 11.3 km/h. It makes the lines more realistic, but the data cannot prove it.

## How I built it

1. **Describe a line simply.** A line is how far the car sits from the centre at each point, every five metres. That turns drawing a line into choosing several hundred numbers, or more on a long circuit.
2. **Solve the easy ones exactly.** The shortest and smoothest lines have a mathematical best answer. They also give the harder search good places to start.
3. **Search for the fastest.** There is no formula for lap time, so the search nudges each point by a millimetre, sees how lap time changes, and takes the most promising step.
4. **Reuse the car** from the lap time simulation, so both projects agree about what a car can do.
5. **Add the map and the second car later,** once the lines held up at 12 circuits.

## Problems I ran into

### The search cheated

The first fastest line was too good. It wove from side to side in ways too quick for the car model to notice, and gained over three seconds that vanished when I checked the line more finely. The search now pays a penalty for weaving, and the gain remains when checked that way.

### It got stuck

Once the car could only change direction at a limited rate, many poor lines had no small move that improved them, so the search stopped early. I start with a loose limit and tighten it step by step. The best stretches from three searches are then joined and searched once more, which gained up to 0.6 seconds.

### The Supercar was up to 11% too quick

I first fitted the Supercar to the line I had really driven at Bathurst. It then came out up to 11% too quick. The likely reason is that a driven line and a computed line do not bend in quite the same places, so the fit made up the difference with extra grip. Fitted on a computed line instead, it is typically about 3% from real lap records.

### Nobody publishes Australian track widths

Without a width there is no racing line to find. For six circuits I worked out the centre and the edges from my own iRacing laps, using how far out any lap went. Escape roads also count as track in that data, which would make some stretches far too wide, so the width is capped. I tested the method on three Grand Prix circuits with known widths before trusting it.

## Checks

- **Known answer:** on an oval, the shortest line found has the length that geometry says it should.
- **Published lines:** the smoothest line was typically within 0.6 metres of the published one at ten of the 12 circuits. At Mexico City and Shanghai it was 1.3 and 2.2 metres away, with nearly the same total curvature, so there seem to be several equally smooth lines.

## Limits

- **Good, not perfect:** the three searches finished up to 0.9 seconds apart at 11 circuits and 2.3 at Austin. Joining them gained up to 0.6 seconds more, so a slightly faster line may still exist.
- **Edges are strict:** real drivers use kerbs and run-off, and the widths were measured from satellite images.
- **The car is simple:** it has no suspension or weight transfer, and small changes of line have a large effect in fast corners, so the gaps between lines are probably exaggerated.
- **Flat circuits:** kerbs, bumps, camber and hills are not in the data. That matters most at Bathurst.
- **Widths in Australia are estimates:** no open source gives them, so treat those lines as less certain than the Grand Prix ones.
- **The Supercar comes from a simulator:** iRacing's ZB Commodore is close to the real car, but it is not the real car.

## Next steps

Let the car use the kerbs, where real drivers gain some of their time. No open data source used here says how wide each one is, so this would need measuring from satellite images.

## Reproduce it

Run the [lap time simulation](../lap-time-simulation) first, then from this folder:

```bash
python run.py
python add_circuits.py  # only with your own iRacing laps on Garage 61
python compare_cars.py  # this too
```

The first takes about ten minutes on four cores and the last about 25. The laps themselves are not in the repository, but the track shapes made from them are in [`tracks/`](tracks). Times for every circuit are in [`results/lines.csv`](results/lines.csv), the car is in [`results/car.csv`](results/car.csv), and the method is in [`src/racelab/lines.py`](../../../src/racelab/lines.py). What each car loses on the other's line is in [`results/cars.csv`](results/cars.csv).

Track shapes from OpenStreetMap are © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the Open Database License. Lap records are from the circuits' Wikipedia pages, read on 30 December 2026.
