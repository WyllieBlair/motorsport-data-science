# Qualifying telemetry comparison

**Question:** where on the lap does one driver gain time on another?

**Answer:** none yet. This project is planned, and this page sets out how it will be done.

## Why it matters

Two qualifying laps can finish a tenth apart and be won in completely different places. Comparing speed around the lap shows which corners made the difference.

## Planned method

1. Line up two laps by distance around the circuit, not by time.
2. Calculate the running time gap and mark where it grows or shrinks.
3. Split the gap into braking, corner speed and straight-line speed.

## Data

Car speed, throttle, brake and position samples from [OpenF1](https://openf1.org), from 2023 onwards.

## How it will be tested

The gap at the end of the lap should match the official difference in lap time.

## Expected difficulties

- The public feed samples only a few times per second, so small differences in braking points cannot be trusted.
- The position and speed samples do not arrive at the same moments and must be interpolated.
