# Sensor anomaly detection

**Question:** how quickly can a failing sensor be caught without false alarms?

**Answer:** none yet. This project is planned, and this page sets out how it will be done.

## Why it matters

A failing sensor can end a race or hide a real fault. Too many false alarms are just as harmful, because engineers stop listening.

## Planned method

1. Add realistic faults to clean telemetry: drift, dropouts, spikes and stuck values.
2. Compare simple limits with models that predict each channel from the others.
3. Measure how long each method takes to raise the alarm, and how often it does so wrongly.

## Data

Car telemetry from [OpenF1](https://openf1.org), with faults added by code so the right answer is known.

## How it will be tested

The methods will be compared at the same false alarm rate, on races that were not used to build them.

## Expected difficulties

- Added faults are cleaner than real ones.
- Public telemetry has only a few channels, far fewer than a team sees.
