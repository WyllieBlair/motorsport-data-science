# Driver versus car performance

**Question:** how much of a result is the driver, and how much is the car?

**Answer:** none yet. This project is planned, and this page sets out how it will be done.

## Why it matters

Results mix the driver with the car, and drivers rarely swap cars. Teammates are the best comparison available, because they share the same machinery.

## Planned method

1. Start with teammate comparisons in qualifying and races.
2. Fit a model with driver and car effects, linked through drivers who changed teams.
3. Report ranges for each driver, not only a ranking.

## Data

Race and qualifying results from the [Jolpica F1 API](https://github.com/jolpica/jolpica-f1).

## How it will be tested

The model should predict teammate results in a season it has not seen better than last year's points do.

## Expected difficulties

- Drivers who never changed teams are linked to the rest only through their teammates.
- Teammates do not always have equal parts or equal strategy.
- Driver form changes over time.
