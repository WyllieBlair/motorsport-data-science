# Lap time simulation

**Question:** how do grip, drag, downforce, mass and power change lap time by circuit?

**Answer:** none yet. This project is planned, and this page sets out how it will be done.

## Why it matters

Before a car runs, a team wants to know whether a circuit rewards downforce or low drag. A simple physical model can answer that surprisingly well.

## Planned method

1. Build a point-mass car model with grip, drag, downforce, mass and power.
2. Solve for the highest speed possible at each point of the circuit, limited by cornering, acceleration and braking.
3. Change one property at a time and compare its effect on lap time by circuit.

## Data

Circuit centre lines and widths from the [TUM racetrack database](https://github.com/TUMFTM/racetrack-database).

## How it will be tested

Simulated speeds and lap times will be compared with real qualifying laps at circuits that were not used to tune the car.

## Expected difficulties

- A point-mass car has no suspension, tyre temperature or weight transfer.
- Real car properties are not public, so they have to be estimated.
