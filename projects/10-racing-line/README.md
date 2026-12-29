# Racing line optimisation

**Question:** how do the shortest, smoothest and fastest lines differ?

**Answer:** none yet. This project is planned, and this page sets out how it will be done.

## Why it matters

The shortest way round a circuit is not the fastest, and neither is the smoothest. The best line trades distance against corner speed.

## Planned method

1. Find the shortest path and the path with least curvature inside the circuit's limits.
2. Search for the line with the lowest lap time, using the car model from the [lap time simulation](../09-lap-time-simulation).
3. Show all three lines on the same circuit, with the time each one takes.

## Data

Circuit centre lines and widths from the [TUM racetrack database](https://github.com/TUMFTM/racetrack-database).

## How it will be tested

The fastest line should beat the other two in the same car model, and will be compared with published racing lines.

## Expected difficulties

- The answer depends on the car model, so it relies on the lap time simulation being finished first.
- Kerbs, bumps, camber and elevation are not in the data.
