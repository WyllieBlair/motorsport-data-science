# Endurance strategy under uncertainty

**Question:** how should an IMSA or WEC team plan fuel, tyres and driver stints around cautions?

**Answer:** none yet. This project is planned, and this page sets out how it will be done.

## Why it matters

Endurance races mix fuel limits, tyre wear, driver time rules and frequent cautions. The best plan is the one that still works when a caution arrives at a bad time.

## Planned method

1. Extend the [strategy simulator](../07-strategy-simulator) with fuel stints, driver changes and full-course cautions.
2. Write the driving time and refuelling rules of one series as constraints.
3. Compare fixed plans with plans that react when a caution comes out.

## Data

Published IMSA and WEC timing sheets. Which races can be used depends on what is available and its terms of use.

## How it will be tested

Plans will be replayed against real races, using only what a team knew at each moment.

## Expected difficulties

- Fuel use is not public and must be inferred from stint lengths.
- Several classes share the track, so traffic matters more than in Formula 1.
