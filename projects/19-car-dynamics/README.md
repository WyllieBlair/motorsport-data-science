# Car dynamics

**Question:** what holds a Formula 1 car back at each point of a lap?

**Answer:** mostly its own power. On 12 pole laps, drivers were flat out for 47% to 75% of the time, when only more power or less drag would help. Another 14% to 30% was spent in corners, waiting for grip, and 11% to 24% braking.

![Share of pole lap time spent flat out, in corners and braking at 12 circuits](../../docs/assets/car-dynamics.png)

[Ride round the laps and watch the forces](../../docs/car-dynamics/index.html).

## Why it matters

Engineers cannot improve everything at once. Knowing what limits the car at each point says which upgrade, wing or set-up is worth the work at each circuit.

## How the forces work

Everything a car does goes through four patches of rubber. Tyres can slow the car, turn it or speed it up, but they share one budget of grip between those jobs. The budget grows when the tyres are pressed harder onto the road.

![Forces regularly reached on 12 pole laps, by speed](../../docs/assets/car-dynamics-speed.png)

Forces are in g, where 1 g equals the car's own weight.

- **Speed makes grip.** Cornering rises from 2.4 g below 100 km/h to 4.7 g between 220 and 260. The air presses harder on the wings and floor as speed climbs, and matches the car's weight at about 178 km/h.
- **Braking gains twice.** Drag helps the tyres slow the car. Drivers reach 4.5 g above 260 km/h but only 1.2 g below 100, which is why they brake hardest first and then ease off.
- **Speeding up fades.** It peaks at 1.4 g between 140 and 180 km/h. Slower than that, the rear tyres have too little grip to use all the power. Faster, drag takes a growing share: above 300 km/h it pulls back with about 0.7 g.
- **Cornering drops off above 260 km/h** because few bends are both that fast and that tight, not because grip runs out.

## Which circuits ask for what?

- **Monza** is the power circuit, flat out for 75% of the lap.
- **The Hungaroring and Mexico City** are the grip circuits, with 29% to 30% of the lap spent waiting in corners.
- **Mexico City** is flat out for the least time, 47%, and brakes the longest, 24%. Its thin air gives less downforce to corner and brake with.

## Do the forces explain anything else?

Three checks against other projects on this site:

| Prediction | Tested against | Rank correlation | Circuits |
|---|---|---|---|
| Extra power helps most where drivers are flat out longest | [Lap time simulation](../09-lap-time-simulation) | 0.71 | 12 |
| Cars gain time as fuel burns off, more at some circuits | [Fuel effect measured in races](../04-tyre-degradation) | 0.89 | 12 |
| Tyres wear faster where a lap works them harder | [Tyre wear measured in races](../04-tyre-degradation) | 0.65 | 11 |

- **Power** is the weakest test. The simulation was fitted to the speed of these same laps, though never to the throttle.
- **Fuel** is the strongest. The model says 100 kg of fuel burned over a race should be worth 0.039 seconds a lap. Races showed 0.055. The model has the order right but is too low, probably because tracks also gain grip as rubber goes down. Longer laps burn more fuel each time round, which accounts for some of the match.
- **Tyre work** is force, times the share of grip in use, times distance. It was chosen before seeing the result.

![Measured tyre wear against the work done by the tyres on one lap, at 11 circuits](../../docs/assets/tyre-work.png)

Predicting each circuit's wear from the other ten, tyre work missed by 0.018 seconds a lap on average, against 0.027 for their plain average. It was closer at only 7 of the 11. Length alone does not explain it: lap length had a rank correlation of 0.35 with wear, and so did tyre work per kilometre, so the total for the lap is what counts. Sakhir wears tyres twice as fast as predicted, most likely because of its rough asphalt.

## Method

1. **Lap:** pole laps from 2024, or 2025 where qualifying in 2024 was wet, rebuilt by the [qualifying telemetry project](../03-qualifying-telemetry).
2. **Limit:** flat out is a throttle of 95% or more, and braking is the brake switch. Everything else counts as waiting for grip. Very short throttle dips on a straight are gear changes and count as flat out.
3. **Forces:** cornering comes from speed and the bend of the published racing line. Speeding up and slowing come from how speed changes. Both are averaged over about 15 metres.
4. **Air:** downforce and drag come from the car fitted in the [lap time simulation](../09-lap-time-simulation), with the air density of each session.
5. **By speed:** the chart shows the force exceeded only 5% of the time in each band. For slowing, only time on the brakes counts.

## Limits

- **Sampling:** speed arrives about four times a second, so short peaks are blurred. Real peaks are higher than shown.
- **The line is not the driver's own.** Cornering force uses a published racing line, so it is least reliable in quick changes of direction.
- **One car for everyone:** downforce, drag and the limit circle on the interactive page are estimates shared by all teams and circuits.
- **Flat out in a corner** counts as limited by power, which is right, but the tyres can still be close to their limit there.
- **Pole laps, not race laps:** race cars are heavier and slower, so tyre work compares circuits and does not measure a race.
- **Eleven or 12 circuits** is a small sample. Other explanations that differ between circuits cannot be ruled out.

## Next steps

Add a roughness score for each circuit's asphalt, which could explain Sakhir. For the balance between front and rear tyres, which this data cannot show, see [handling balance](../22-handling-balance).

## Reproduce it

Run the [lap time simulation](../09-lap-time-simulation) and [tyre degradation](../04-tyre-degradation) projects first, then from this folder:

```bash
python run.py
```

It takes a few seconds once the laps are downloaded. Results for each circuit are in [`results/circuits.csv`](results/circuits.csv), and the method is in [`src/racelab/forces.py`](../../src/racelab/forces.py).
