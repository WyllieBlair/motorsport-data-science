# Live pit wall dashboard

**Question:** what would a strategist need to see, lap by lap, in a replayed race?

**Answer:** none yet. This project is planned, and this page sets out how it will be done.

## Why it matters

A strategist has seconds to decide. The hard part is choosing what to show, and leaving the rest out.

## Planned method

1. Replay a finished race lap by lap, showing only what was known at that moment.
2. Show gaps, tyre age, pit windows and the chance of a safety car.
3. Bring in the results of the other projects as they are finished.

## Data

Recorded race data from [OpenF1](https://openf1.org). It will replay past races, not follow live ones.

## How it will be tested

A user should be able to answer a set list of strategy questions from the screen, faster than from a timing page.

## Expected difficulties

- It depends on the tyre, undercut and safety car projects for its predictions.
- A replay is tidier than a live feed, which has delays and gaps.
