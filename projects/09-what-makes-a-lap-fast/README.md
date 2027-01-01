# What makes a lap fast

One percent more grip gains more time than one percent more power, at every circuit I tried.

**In short:** In a simple car model, improving grip by 1% is worth more than improving anything else by 1%, at all 12 circuits. That holds even though drivers were flat out for 47% to 75% of those pole laps, held back only by power and drag. The path matters too: the shortest line is 15.3 seconds a lap slower than the fastest one.

![Share of pole lap time spent flat out, in corners and braking at 12 circuits](../../docs/assets/car-dynamics.png "Each row is one lap. Dark is time flat out, grey is time in corners waiting for grip and blue is time on the brakes.")

[Ride round the laps and watch the forces](../../docs/car-dynamics/index.html), or [follow the racing lines round 23 circuits](../../docs/racing-line/index.html).

## Why it matters

Engineers cannot improve everything at once. Knowing what limits the car at each point says which upgrade, wing or set-up is worth the work at each circuit, and drivers need to know which path makes the most of it.

## Results

I asked three questions, each building on the one before.

| Question | Answer |
|---|---|
| What holds the car back? | Power, for 47% to 75% of a pole lap. Waiting for grip takes 14% to 30%, and braking 11% to 24% |
| What is worth improving? | Grip first, then weight. The best wing depends on the circuit |
| Which way round? | The fastest line is 2.6 seconds a lap quicker than the smoothest, and different cars need different lines |

![A Formula 1 car from above, with its grip, power, downforce, drag and mass in the model and what one percent of each is worth](../../docs/assets/model-car.svg "The simple car behind the answers. The ranges cover 12 circuits, and the outline is a generic 2024 car.")

The three share one car. It is fitted to the speed of real pole laps, because teams do not publish what theirs can do. The parts also check each other: circuits where drivers are flat out longest tend to be the ones where the model gains most from extra power, and circuits that work the tyres harder tend to have [faster degradation](../04-tyres-and-race-pace/README.md#why-do-tyres-degrade-faster-at-some-circuits).

## What holds the car back?

Everything a car does goes through four patches of rubber. Tyres can slow the car, turn it or speed it up, but they share one budget of grip between those jobs. The budget grows when the tyres are pressed harder onto the road.

![Forces regularly reached on 12 pole laps, by speed](../../docs/assets/car-dynamics-speed.png "Higher means more force. Cornering and braking climb with speed because the air presses the car down harder.")

Forces are in g, where 1 g equals the car's own weight.

A faster car has more grip. Cornering rises from 2.4 g below 100 km/h to 4.7 g between 220 and 260, because the air presses harder on the wings and floor as speed climbs. It matches the car's weight at about 178 km/h.

Braking gains twice, because drag helps the tyres slow the car. Drivers reach 4.5 g above 260 km/h but only 1.2 g below 100, which is why they brake hardest first and then ease off. Speeding up goes the other way. It peaks at 1.4 g between 140 and 180 km/h, and above 300 km/h drag pulls back with about 0.7 g.

Monza is the power circuit, flat out for 75% of the lap. The Hungaroring and Mexico City are the grip circuits, with 29% to 30% of the lap spent waiting in corners.

**Do the forces explain anything else?** I made three checks against other measurements:

| Prediction | Tested against | Rank correlation | Circuits |
|---|---|---|---|
| Extra power helps most where drivers are flat out longest | The lap time simulation below | 0.71 | 12 |
| Cars gain time as fuel burns off, more at some circuits | [Fuel effect measured in races](../04-tyres-and-race-pace) | 0.89 | 12 |
| Tyres degrade faster where a lap works them harder | [Tyre degradation measured in races](../04-tyres-and-race-pace) | 0.65 | 11 |

Power is the weakest test, because the simulation was fitted to the speed of these same laps, though never to the throttle.

[Full notes and code](car-dynamics).

## What is worth improving?

The simulated car is a single point with grip, downforce, drag, power and mass. It finds the highest speed each corner allows, then works forwards for acceleration and backwards for braking. Changing one property by 1% shows what it is worth:

![Seconds gained per lap from 1% more grip, power or downforce, or 1% less mass or drag, at 12 circuits](../../docs/assets/lap-time-sensitivity.png "Darker means more time gained from a change of one percent.")

Grip is worth 0.27 to 0.45 seconds, more than any other property at every circuit. Mass comes second everywhere: one percent is about 8 kg, so each kilogram costs 0.02 to 0.03 seconds. Power is worth 0.19 seconds at Spa-Francorchamps and 0.07 at the Hungaroring.

**Choosing the wing.** More wing gives grip in corners and costs speed on the straights. At the Hungaroring, 10% more downforce is worth having even if it adds up to 41% more drag. At Monza, Silverstone and Spa-Francorchamps it is worth only 10% to 11%.

![Extra drag worth accepting for 10% more downforce at 12 circuits](../../docs/assets/lap-time-simulation.png "A longer bar means downforce is worth more there. At the Hungaroring, 10% more downforce is worth it even with 41% more drag.")

**Predicting a circuit it has never seen.** Each circuit was predicted by a car fitted to the other 11. The typical error is 1.9% in lap time and 12 km/h in speed. That is far too coarse to predict a grid, and better suited to comparing circuits.

![Simulated and real speed round Austin, a typical result](../../docs/assets/lap-time-trace.png "The closer the two lines, the better the simulation.")

| Circuit | Pole lap | Predicted | Error |
|---|---|---|---|
| Sakhir | 89.18 s | 86.32 s | -3.2% |
| Suzuka | 88.20 s | 84.71 s | -4.0% |
| Shanghai | 93.66 s | 90.18 s | -3.7% |
| Montreal | 72.00 s | 72.14 s | +0.2% |
| Spielberg | 64.31 s | 65.89 s | +2.5% |
| Silverstone (2025) | 84.89 s | 85.15 s | +0.3% |
| Hungaroring | 75.23 s | 74.98 s | -0.3% |
| Spa-Francorchamps (2025) | 100.56 s | 103.05 s | +2.5% |
| Monza | 79.33 s | 80.41 s | +1.4% |
| Austin | 92.33 s | 90.99 s | -1.5% |
| Mexico City | 75.95 s | 75.20 s | -1.0% |
| Interlagos (2025) | 69.51 s | 67.63 s | -2.7% |

Some circuits are predicted too quick, and the likely reason is grip. Changing only the car's grip until it matched each pole lap, for every dry session from 2023 to 2025, showed that Sakhir and Suzuka needed 3% to 7% less every year. Both always get the hardest tyres. Shanghai was 5% short in 2024 and 2% above in 2025, after the track was [completely resurfaced](https://www.formula1.com/en/latest/article/need-to-know-the-most-important-facts-stats-and-trivia-ahead-of-the-2026-chinese-grand-prix.2KbEu5okNlIMtVgklEpGJT). The model was not told about that. I have not explained Interlagos yet.

![Grip shown by the pole lap at 12 circuits in three seasons, coloured by tyre compound](../../docs/assets/lap-time-grip.png "Right of the line, the lap showed more grip than the shared car in my model. Each mark is one season.")

[Full notes and code](lap-time-simulation).

## Which way round?

The simulation used a published racing line. Here the line is worked out for the car itself.

![The three lines through a pair of corners at the Hungaroring, with their place across the track and speed](../../docs/assets/racing-line.png "The drawing is the track from above. The graphs show where each line sits across the track, then how fast the car is going.")

The fastest line swings back across the track between these two corners, so it can take the second in a wider arc. The gain is large because downforce grows with speed: a slightly gentler bend allows more speed, which brings more grip, which allows more speed again.

| Line | What it minimises | Average time lost | Range | Length against the fastest |
|---|---|---|---|---|
| Shortest | Distance | 15.3 s | 7.8 to 24.4 s | 63 m shorter |
| Smoothest | Total curvature | 2.6 s | 0.9 to 4.2 s | 8 m shorter |
| Fastest | Lap time | 0 | | |

![Seconds a lap slower than the fastest line, at 12 circuits](../../docs/assets/racing-line-losses.png "The blue line is the fastest way round. Further right means more time lost.")

**The line real cars follow.** I fitted the car again for each kind of line and predicted the pole lap at a circuit it had not seen. The fastest line gave a speed error of 11.3 km/h, the smoothest 12.0, and the shortest 19.9. Lap time could not separate the first two, so this is a hint and not proof.

**Different cars need different lines.** I fitted a second car, a Supercar, and the two swapped lines at 23 circuits, 11 of them Australian:

| Car | Line | Average time lost | Range |
|---|---|---|---|
| Supercar | Fastest for an F1 car | 2.5 s | 0.8 to 6.6 s |
| F1 car | Fastest for a Supercar | 1.5 s | 0.4 to 3.0 s |
| Supercar | Smoothest | 1.7 s | 0.6 to 3.7 s |

![Seconds a lap each car loses on the other's fastest line, at 23 circuits](../../docs/assets/racing-line-cars.png "Further right means that borrowing the other car's line costs more.")

The Supercar is fitted to my own laps in iRacing, a simulator, and I assumed its weight and downforce. The F1 car's fitted downforce is over five times the figure I assumed for the Supercar, so the F1 car gains more by carrying speed. The Supercar's laps were 2.9% away from the real lap record on average at the 11 Australian circuits, and my own six iRacing laps at Bathurst were all closer to the Supercar's line than to the F1 car's.

[Full notes and code](racing-line).

## How I built it

The corners came first. The highest speed for each one comes straight from grip, downforce and weight, and one sweep forwards and one backwards fill in the rest of the lap. What teams don't publish, I fitted: I searched for the car whose speed best matches real pole laps, which come from my work on [comparing laps](../21-comparing-laps). Each circuit is then predicted by a car that never saw it, which is the only fair test of a fitted model.

The shortest and smoothest lines have an exact answer. There is no formula for the fastest, so a search nudges each point and keeps what helps.

What limits the car comes almost entirely from the throttle and brake, so that result does not depend on the fitted car. I chose the formula for tyre work before comparing it with measured degradation.

## Problems I ran into

### The search cheated

The first fastest line was too good. It wove from side to side in ways too quick for the car model to notice, and gained over three seconds that vanished when I checked the line more finely. The search now pays a penalty for weaving.

### Too slow at Monza

The first car was about 20 km/h too slow on Monza's longest straight. It had no DRS, the flap that opens on straights to cut drag. I added a lower drag for exactly the stretches where the telemetry shows it open, and the speed error fell at all 12 circuits.

### Some circuits had changed

Some published layouts no longer match the circuit. Each is now laid over the real positions first, and rejected if the two are typically more than 8 metres apart. That caught four circuits.

### Gear changes looked like corners

The throttle drops for a moment at each gear change. By the simple rule, that counted as waiting for grip in the middle of a straight. A dip shorter than half a second with little cornering now counts as flat out.

### The Supercar was up to 11% too quick

I first fitted it to the line I had really driven at Bathurst. A driven line and a computed one do not bend in quite the same places, so the fit made up the difference with extra grip. Fitted on a computed line, it is typically about 3% from real lap records.

### Nobody publishes Australian track widths

For six circuits I worked out the centre and edges from my own iRacing laps. I tested the method on three Grand Prix circuits with known widths before trusting it, and it was wrong by 1.2 to 1.7 metres on average.

## Limits

- One simple car for every circuit. It is a single point, with no suspension, tyre temperature or weight transfer. Real teams fit different wings at different circuits.
- The car's properties are fitted to lap data, not measured on a real car. Some can stand in for each other, such as power and drag. The fitted car has about 780 horsepower, while F1 engines are usually said to make [around 1,000](https://www.redbull.com/au-en/how-much-horsepower-do-f1-cars-have) at their peak. Use it to compare changes, not as a description of a real car.
- Speed arrives about four times a second, so short peaks are blurred and real forces are higher than shown.
- The lines are good, not perfect. The searches finished up to 0.9 seconds apart at 11 circuits and 2.3 at Austin, so a slightly faster line may exist. Kerbs, camber and hills are left out.
- Widths in Australia are estimates, and the Supercar comes from a simulator, with its weight and downforce assumed.
- Eleven or 12 circuits is a small sample.
- Pole laps, not race laps. Race cars are heavier and slower.

## Next steps

- Give the car a grip for each tyre compound, and look for a reason behind Interlagos.
- Add a roughness score for each circuit's asphalt, which could explain why tyres degrade so fast at Sakhir.
- Let the car use the kerbs. No open data source used here says how wide each one is.

## Sources

- [OpenF1](https://openf1.org/docs): timing, tyres and car data, sampled about 3.7 times a second, from 2023 on.
- [TUM racetrack database](https://github.com/TUMFTM/racetrack-database): track centre lines and widths.
- FIA, [2026 rules announcement](https://fia.com/node/51855): the largest wheelbase and width allowed before 2026, used in the drawing of the car.
- Milliken and Milliken, [Race Car Vehicle Dynamics](https://saemobilus.sae.org/content/r-146/) (SAE): the standard text on grip, load and balance.
- Heilmeier and others, [Minimum curvature trajectory planning and control for an autonomous race car](https://portal.fis.tum.de/en/publications/minimum-curvature-trajectory-planning-and-control-for-an-autonomo/) (2020): the method behind the smoothest line.
- Pirelli's tyre choices for [Sakhir](https://www.formula1.com/en/latest/article/what-tyres-will-the-teams-and-drivers-have-for-the-2025-bahrain-grand-prix.7gnHbNpm0OJQIjPqsWoyof) and [Suzuka](https://www.formula1.com/en/latest/article/what-tyres-will-the-teams-and-drivers-have-for-the-2025-japanese-grand-prix.5dxDtDqIkRerswA1JSKpDC).

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python lap-time-simulation/run.py   # downloads laps, about 30 minutes the first time
python racing-line/run.py           # about ten minutes on four cores
python car-dynamics/run.py          # needs the tyre results too
```

The notes for the racing line explain how to add the Australian circuits, which needs your own iRacing laps. Track shapes come from the [TUM racetrack database](https://github.com/TUMFTM/racetrack-database), and some Australian ones are © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the Open Database License.
