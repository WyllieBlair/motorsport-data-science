# Safety car probability model

**Question:** how likely is a safety car on any given lap at each circuit?

**Answer:** none yet. This project is planned, and this page sets out how it will be done.

## Why it matters

A safety car makes a pit stop much cheaper. A strategist needs a sensible probability for each circuit and lap, not a guess.

## Planned method

1. Record every safety car and virtual safety car, with the lap it started.
2. Estimate the chance per lap for each circuit, sharing information between circuits because each hosts few races.
3. Pass the result to the [strategy simulator](../07-strategy-simulator), which now uses one pooled rate for every circuit.

## Data

Race control messages from [OpenF1](https://openf1.org) from 2023 onwards. Earlier seasons will need another source.

## How it will be tested

The probabilities should be well calibrated on seasons held out from the fit: events given a 30% chance should happen about 30% of the time.

## Expected difficulties

- Safety cars are rare, so estimates for a single circuit will have wide ranges.
- Race control's approach and the circuits themselves change over the years.
