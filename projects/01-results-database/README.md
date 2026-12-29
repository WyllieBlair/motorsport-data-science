# Motorsport results database

**Question:** can one tested SQL database answer questions across every F1 season?

**Answer:** yes, for results. Season points rebuilt from individual race results match the official table for 1,563 of 1,566 scoring drivers since 1950. The three that differ appear to be errors in the source's standings.

![Two titles decided by dropped scores](../../docs/assets/results-database.png)

## Why it matters

A single race result is easy to look up. Questions that span seasons need clean, connected tables, and scoring rules that changed over the years. The other projects can use the same database.

## Questions answered

Each query is in [`queries`](queries), with its full answer in [`results`](results).

**Which titles would have changed if every score counted?** Two. Graham Hill outscored John Surtees by 41 to 40 in 1964, and Alain Prost outscored Ayrton Senna by 105 to 94 in 1988. This assumes everyone would have raced the same way under different rules.

**How often does the car starting first win, and how many starters are classified as finishers?**

| Decade | Wins from first on the grid | Starters classified |
|---|---|---|
| 1950s | 42% | 52% |
| 1960s | 37% | 55% |
| 1970s | 37% | 54% |
| 1980s | 28% | 47% |
| 1990s | 43% | 53% |
| 2000s | 50% | 70% |
| 2010s | 51% | 82% |
| 2020s | 56% | 87% |

**Who most often reaches the top ten from outside it on the grid?** Since 2010, with at least 50 such starts: Sergio Pérez (46%), Sebastian Vettel (45%) and Carlos Sainz (40%). This partly reflects quick cars starting out of place.

**Where does the starting order matter most?** Since 2010, finishers moved fewest places at Suzuka and Yas Marina (2.7 on average) and most at Sepang (4.0).

## Method

1. **Download** races, results, sprints, qualifying and standings from the [Jolpica F1 API](https://github.com/jolpica/jolpica-f1), staying within its rate limits and keeping a local copy.
2. **Load** them into a SQLite database. The [schema](../../src/racelab/schema.sql) enforces its own rules: unknown drivers, duplicate races and negative points are rejected.
3. **Apply the scoring rules of the time.** Until 1990 only a driver's best scores counted, and from 1967 to 1980 each part of the season was counted separately. These rules are a table in the database.
4. **Check** the calculated season totals against the official standings.

## Checks

| Totals compared | Match |
|---|---|
| Drivers, 1950 to 2026 | 1,563 of 1,566 |
| Constructors, 1979 to 2026 | 494 of 496 |

Every mismatch, explained:

| Season | Name | Source says | Calculated | Why |
|---|---|---|---|---|
| 1967 | Jack Brabham | 48 | 46 | The source includes his 2 dropped points. [Wikipedia](https://en.wikipedia.org/wiki/1967_Formula_One_season) gives 46. |
| 1977 | Niki Lauda | 70 | 72 | The source's own race results add up to 72, as on [Wikipedia](https://en.wikipedia.org/wiki/1977_Formula_One_season). |
| 1977 | Carlos Reutemann | 41 | 42 | As above, with 42. |
| 2007 | McLaren | 0 | 218 | Excluded from the constructors' championship. |
| 2020 | Racing Point | 195 | 210 | Docked 15 points. |

One rule was found through these checks. Three drivers scored with two shared cars in a single race, and the source's totals only match if the better score alone counts. For Farina and Trintignant in 1955, [Wikipedia](https://en.wikipedia.org/wiki/1955_Formula_One_season) counts both scores instead, so sources disagree there.

## Limits

- Constructors before 1979 are not checked, because only a team's best car counted for part of that time.
- Qualifying data starts in 1994, and the source has not been checked against a second one beyond the mismatches above.
- Lap times and pit stops are not loaded.
- A car can be classified without reaching the flag, so "classified" is not quite the same as "finished".

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run makes about 550 requests. The API allows 500 an hour, so it pauses and can take over an hour. The database is then in `data/f1.sqlite`. It is not in the repository.

Data: [Jolpica F1](https://github.com/jolpica/jolpica-f1), [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The tables in `results` are derived from it and carry the same licence.
