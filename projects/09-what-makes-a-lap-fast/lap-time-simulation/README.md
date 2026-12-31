# Lap time simulation

_The full notes for one part of [What makes a lap fast](../README.md)._

**Question:** how do grip, drag, downforce, weight and power change lap time at each circuit?

**Answer:** grip matters most everywhere, but the best wing depends on the circuit. At the Hungaroring, 10% more downforce is worth having even if it adds up to 41% more drag. At Monza, Silverstone and Spa-Francorchamps it is worth only 10% to 11%.

![Extra drag worth accepting for 10% more downforce at 12 circuits](../../../docs/assets/lap-time-simulation.png)

## Why it matters

Teams choose how much wing to run at each circuit. More wing gives grip in corners and costs speed on the straights, so the right choice depends on the track.

## Results

Seconds gained per lap by improving one property by 1%.

![Seconds gained per lap from 1% more grip, power or downforce, or 1% less mass or drag, at 12 circuits](../../../docs/assets/lap-time-sensitivity.png)

- **Grip** is worth 0.27 to 0.45 seconds, more than any other property at every circuit.
- **Mass** comes second everywhere. One percent is about 8 kg, so each kilogram costs 0.02 to 0.03 seconds.
- **Power** is worth 0.19 seconds at Spa-Francorchamps and 0.07 at the Hungaroring.
- **Mexico City** stands out because its thin air cuts both downforce and drag.

## Method

1. **Car:** a single point with tyre grip, downforce, drag, power and mass. It also has a limit on how much grip it can use to accelerate and to brake, and less drag where the pole lap had its rear wing flap (DRS) open.
2. **Line:** the published racing line for each circuit from the [TUM racetrack database](https://github.com/TUMFTM/racetrack-database), with air density from the weather in the session.
3. **Speed:** find the highest speed each corner allows, then work forwards for acceleration and backwards for braking.
4. **Fit:** real car properties are not public, so they are estimated by matching the speed of real pole laps, rebuilt by the [qualifying telemetry project](../../21-comparing-laps/qualifying). Laps are from 2024, or 2025 where qualifying in 2024 was wet. Mass is fixed at 808 kg: the 2024 minimum weight and an assumed 10 kg of fuel.
5. **Change one thing at a time** and compare lap times.

## Does it predict a circuit it has never seen?

Each circuit was predicted by a car fitted to the other 11.

![Simulated and real speed round Austin, a typical result](../../../docs/assets/lap-time-trace.png)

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

The typical error is 1.9% in lap time and 12 km/h in speed. That is far too coarse to predict a grid, where a second covers most of the field. It is better suited to comparing circuits, because the same car is used for both sides of each comparison.

**Do teams agree with the advice?** When downforce and drag were fitted to each circuit alone, circuits where the model says a wing is worth more tended to run more drag. The rank correlation is 0.76 across 12 circuits. Both numbers come from the same model, so this is encouraging but not independent proof.

## Why are some circuits predicted too quick?

Four circuits came out more than 2.5% too quick: Sakhir, Suzuka, Shanghai and Interlagos. The likely reason is grip, from tyres and from the track surface.

The test takes the car fitted above, changes only its grip until it matches one pole lap, and repeats that for every dry session from 2023 to 2025.

![Grip shown by the pole lap at 12 circuits in three seasons, coloured by tyre compound](../../../docs/assets/lap-time-grip.png)

- **Sakhir and Suzuka have less grip every year.** They needed 3% to 7% less than the shared car in all three seasons, so this is not about cars early in one season. Both races always get the hardest set of tyres that [Pirelli](https://www.formula1.com/en/latest/article/what-tyres-will-the-teams-and-drivers-have-for-the-2025-japanese-grand-prix.5dxDtDqIkRerswA1JSKpDC) makes. Across all sessions, laps on the C3 compound showed 5% less grip than the shared car, and laps on the softer C5 showed 2% more.
- **Shanghai was the surface.** It was 5% short of grip in 2024 and 2% above in 2025, on the same compound. The track was [completely resurfaced in August 2024](https://www.formula1.com/en/latest/article/need-to-know-the-most-important-facts-stats-and-trivia-ahead-of-the-2026-chinese-grand-prix.2KbEu5okNlIMtVgklEpGJT), and Pirelli said grip rose significantly. No other circuit changed as much between those two years. The model was not told about it.
- **Interlagos is still open.** It was 4% to 5% short in 2023 and 2025, on a middle compound.

Tyres and circuits cannot be fully separated here. Pirelli picks hard tyres for circuits that are tough on them, so the tyre and the surface usually change together.

## The car dynamics

The results above follow from how forces build on a car. The [car dynamics project](../car-dynamics) checks them against things this fit never used.

- **Grip and downforce work together.** A tyre pushes about as hard as it is pressed onto the road. The fitted car is pressed down by its own weight again at about 178 km/h, so its corners get easier as they get faster. That is why a wing pays at the Hungaroring, where 29% of the lap is spent waiting for grip.
- **Drag grows with speed too.** Power matters most where drivers are flat out for longest. Ranked by time spent flat out, the 12 circuits line up with the gain from extra power (rank correlation 0.71).
- **Weight is always there.** It has to be sped up, slowed and turned everywhere. Cars burn about 100 kg of fuel in a race, so this model says they should gain 0.039 seconds a lap as it goes. The [tyre project](../../04-tyres-and-race-pace/tyre-wear) measured 0.055 in real races. The order of the circuits matches closely (0.89), and a track that gains grip during the race probably explains some of the difference.

## What helped and what did not

- **DRS helped.** Lowering drag where the flap was open cut the speed error from 12.8 to 11.8 km/h, and it fell at all 12 circuits. Lap time error stayed about the same.
- **Letting the car choose its wing did not.** A car that picked its own best wing for each circuit chose far too much downforce, and its speed error rose to 13.9 km/h. The final car keeps one wing everywhere.
- **Hills barely mattered.** Adding slopes from the height in the position data changed the speed error by only 0.1 km/h, so they were left out.

## How I built it

1. **Corners first.** The highest speed for each corner comes straight from grip, downforce and weight.
2. **Two sweeps.** One pass forwards limits how quickly the car can speed up, and one backwards limits how late it can brake. Both start at the slowest corner, where the speed is most certain.
3. **Fit what is not published.** Teams do not share grip, power or drag. I searched for the car whose speed best matches real pole laps, and measured the error as time per metre, so that it adds up to the lap time.
4. **Check against formulas.** Tests compare a steady corner and the top speed with the textbook answers, and check that every improvement makes the lap quicker.
5. **Hide a circuit.** Each circuit is predicted by a car that never saw it, which is the only fair test of a fitted model.

## Problems I ran into

### Too slow at Monza

The first car was about 20 km/h too slow on Monza's longest straight. It had no DRS, the flap that opens on straights to cut drag. The telemetry records when the flap is open, so I added a lower drag for exactly those stretches. The speed error fell at all 12 circuits.

### The drawn track was jagged

The bend of a corner is worked out from neighbouring points, so a small wobble in the drawing looks like a sudden turn, and the simulated car slows for it. The curvature is now averaged over about eight metres.

### Some circuits had changed

Some published layouts no longer match the circuit. Comparing a pole lap with a corner that no longer exists would spoil the fit without any warning. Each layout is now laid over the real positions first, and is rejected if the two are typically more than 8 metres apart. That caught four circuits.

### Wet qualifying

Silverstone, Spa-Francorchamps and Interlagos had wet qualifying in 2024. The first version left them out, which cut the test to nine circuits. They now use dry sessions from 2025.

## Limits

- **One car for every circuit:** real teams change wings, and track surfaces and tyre compounds differ. The test above suggests grip is the largest source of error.
- **A single point:** there is no suspension, tyre temperature, weight transfer or gear change.
- **Banking and crests:** neither is in the model.
- **Estimated properties:** some can stand in for each other, such as power and drag, so the fitted car is a useful stand-in and not a measurement of a real one.
- **Missing circuits:** four of the 16 circuits found in both sources are left out. Melbourne, Catalunya, Zandvoort and Yas Marina did not match the published line within 8 metres, mostly because their layouts have changed.

## Next steps

Give the car a grip for each tyre compound, and look for a reason behind Interlagos. The [racing line project](../racing-line) replaces the published line with one found for this car.

## Reproduce it

Install the repo as described in the [main README](../../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads laps, which takes around 30 minutes within OpenF1's free limit. Later runs take about two minutes. The compounds in [`tyres.csv`](tyres.csv) come from the Wikipedia page of each race. The car is in [`src/racelab/laptime.py`](../../../src/racelab/laptime.py) and the fit in [`src/racelab/carfit.py`](../../../src/racelab/carfit.py).
