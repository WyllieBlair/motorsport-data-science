# Pit stop and undercut analysis

**Question:** when does an undercut work, and what is it worth?

**Answer:** none yet. This project is planned, and this page sets out how it will be done.

## Why it matters

Stopping one lap before a rival can gain a place without an overtake. Teams need to know how much that is worth and when it backfires.

## Planned method

1. Find pairs of cars that were close on track and stopped within a few laps of each other.
2. Measure how the gap changed from before the first stop to after the second.
3. Relate the gain to tyre wear, circuit, traffic at the exit and stop time.

## Data

Laps, gaps, stints and pit stops from [OpenF1](https://openf1.org), from 2023 onwards.

## How it will be tested

A model of the gain should predict undercuts in races it has not seen better than one average value per circuit.

## Expected difficulties

- Teams try an undercut only when they expect it to work, so attempts are not a fair sample.
- A slow stop can look like a failed undercut and must be separated out.
