# Trackside computer vision

**Question:** can gaps and racing lines be measured from video?

**Answer:** none yet. This project is planned, and this page sets out how it will be done.

## Why it matters

Video holds information that timing data misses, such as the line a car takes and the exact gap between two cars.

## Planned method

1. Detect and track cars in footage from a fixed camera.
2. Convert pixels to distances, using points on the track with known positions.
3. Measure gaps and racing lines, with an error estimate for each.

## Data

Footage that can be used and shared freely, such as sim racing recordings. Broadcast footage will not be used without permission.

## How it will be tested

Measured gaps will be checked against known timing for the same laps.

## Expected difficulties

- Distances get less certain further from the camera.
- Moving cameras, rain and overlapping cars all make tracking harder.
