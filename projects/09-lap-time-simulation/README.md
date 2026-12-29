# Lap time simulation

**Question:** how do grip, drag, downforce, mass and power change lap time by circuit?

**Answer:** grip matters most everywhere, but the best wing depends on the circuit. At the Hungaroring, 10% more downforce is worth having even if it adds up to 45% more drag. At Monza it is worth only 11%.

![Extra drag worth accepting for 10% more downforce at nine circuits](../../docs/assets/lap-time-simulation.png)

## Results

Seconds gained per lap by improving one property by 1%.

![Seconds gained per lap from 1% more grip, power or downforce, or 1% less mass or drag, at nine circuits](../../docs/assets/lap-time-sensitivity.png)

- **Grip** is worth 0.26 to 0.44 seconds, more than any other property at every circuit.
- **Mass** comes second everywhere. One percent is about 8 kg, so each kilogram costs 0.02 to 0.03 seconds.
- **Power** is worth twice as much at Monza as at the Hungaroring.
- **Mexico City** stands out because its thin air cuts both downforce and drag.

## Method

1. **Car:** a single point with tyre grip, downforce, drag, power and mass. It also has a limit on how much grip it can use to accelerate and to brake.
2. **Line:** the published racing line for each circuit from the [TUM racetrack database](https://github.com/TUMFTM/racetrack-database), with air density from the weather on the day.
3. **Speed:** find the highest speed each corner allows, then work forwards for acceleration and backwards for braking.
4. **Fit:** real car properties are not public, so they are estimated by matching the speed of real 2024 pole laps, rebuilt by the [qualifying telemetry project](../03-qualifying-telemetry). Mass is fixed at 808 kg: the minimum weight and an assumed 10 kg of fuel.
5. **Change one thing at a time** and compare lap times.

## Does it predict a circuit it has never seen?

Each circuit was predicted by a car fitted to the other eight.

![Simulated and real speed round Monza](../../docs/assets/lap-time-trace.png)

| Circuit | Pole lap | Predicted | Error |
|---|---|---|---|
| Sakhir | 89.18 s | 86.55 s | -3.0% |
| Suzuka | 88.20 s | 84.30 s | -4.4% |
| Shanghai | 93.66 s | 90.02 s | -3.9% |
| Montreal | 72.00 s | 72.49 s | +0.7% |
| Spielberg | 64.31 s | 66.54 s | +3.5% |
| Hungaroring | 75.23 s | 75.82 s | +0.8% |
| Monza | 79.33 s | 80.40 s | +1.4% |
| Austin | 92.33 s | 91.17 s | -1.3% |
| Mexico City | 75.95 s | 75.23 s | -0.9% |

The typical error is 2.2% in lap time and 13 km/h in speed. That is far too coarse to predict a grid, where a second covers most of the field. It is better suited to comparing circuits, because the same car is used for both sides of each comparison.

At Monza the simulated car is about 20 km/h too slow on the longest straight. Teams bring a smaller wing there and open the rear wing flap (DRS) on two straights, and this car does neither.

**Do teams agree with the advice?** When downforce and drag were fitted to each circuit alone, circuits where the model says a wing is worth more did tend to run more drag. The rank correlation is 0.58, but nine circuits are too few to be sure.

## Limits

- **One car for every circuit:** real teams change wings, and track surfaces and tyre compounds differ. This is probably the largest source of error.
- **A single point:** there is no suspension, tyre temperature, weight transfer or gear change.
- **Flat circuits:** hills and banking are not in the data. This hurts most at places such as Austin and Spielberg.
- **Estimated properties:** some can stand in for each other, such as power and drag, so the fitted car is a useful stand-in and not a measurement of a real one.
- **Missing circuits:** seven of the 16 circuits found in both sources are left out. Silverstone, Spa-Francorchamps and Interlagos were wet. Melbourne, Catalunya, Zandvoort and Yas Marina did not match the published line within 8 metres, mostly because their layouts have changed.

## Next steps

Give the car DRS and a wing level for each circuit, and use dry sessions from other seasons for the wet circuits. The [racing line project](../10-racing-line) replaces the published line with one found for this car.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads laps, which takes around 15 minutes within OpenF1's free limit. Later runs take about a minute. The car is in [`src/racelab/laptime.py`](../../src/racelab/laptime.py) and the fit in [`src/racelab/carfit.py`](../../src/racelab/carfit.py).
