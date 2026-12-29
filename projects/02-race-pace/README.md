# Race pace report

**Question:** who was really quickest once pit laps, safety cars and outliers are removed?

**Answer:** none yet. This project is planned, and this page sets out how it will be done.

## Why it matters

The finishing order hides true speed. Safety cars, traffic, pit laps and tyre age all blur who had the quickest car on the day.

## Planned method

1. Remove pit laps, first laps, safety car laps and outliers, using the cleaning rules from the [tyre degradation model](../04-tyre-degradation).
2. Compare drivers on clean laps, allowing for tyre compound, tyre age and fuel.
3. Report each gap with its uncertainty, so close drivers are not ranked by noise.

## Data

Lap times, stints and race control messages from [OpenF1](https://openf1.org), from 2023 onwards.

## How it will be tested

Pace from one half of a race should predict pace in the other half better than raw average lap time does.

## Expected difficulties

- Drivers often manage their pace, so a clean lap is not always a full-effort lap.
- Fuel loads are not public, so lap number has to stand in for fuel.
