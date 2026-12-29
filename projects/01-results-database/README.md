# Motorsport results database

**Question:** can one tested SQL database answer questions across every F1 season?

**Answer:** none yet. This project is planned, and this page sets out how it will be done.

## Why it matters

A single race result is easy to look up. Questions that span seasons, such as who gains most places from poor grid slots, need clean and connected tables. The other projects can use the same database.

## Planned method

1. Load race, qualifying, pit stop and standings records into a relational database.
2. Write tests for the things that go wrong in results data: missing drivers, shared cars, changed points systems and duplicate entries.
3. Answer a set of questions in plain SQL, with each query published beside its answer.

## Data

The [Jolpica F1 API](https://github.com/jolpica/jolpica-f1), the community successor to Ergast, covers results from 1950 onwards.

## How it will be tested

Season totals calculated from the database should match the official championship standings, with every mismatch explained.

## Expected difficulties

- Scoring rules changed many times, and some seasons dropped a driver's worst results.
- Early seasons have less detail: lap times and pit stops exist only for later years.
