# Motorsport results database

**Question:** can one tested SQL database answer questions across every F1 season?

**Answer:** yes, for results. Season points rebuilt from individual race results match the official table for 1,563 of 1,566 scoring drivers since 1950, and for 675 of 690 constructors since 1958. Every difference is explained below. It also holds 640,000 lap times.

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

**How often does the leader after lap 1 win?** About half the time before 2010 (48% in 1996 to 1999 and 51% in the 2000s), 63% in the 2010s and 55% in the 2020s so far.

**How often do cars stop?** Classified cars made 2.7 stops each in 2011, the first season with pit stop data, and 1.4 in 2018. It has been between 1.6 and 2.0 every season since. A visit to the pit lane takes about 23 to 25 seconds from entry to exit.

## Method

1. **Download** races, results, sprints, qualifying and standings from the [Jolpica F1 API](https://github.com/jolpica/jolpica-f1), staying within its rate limits and keeping a local copy. Lap times (since 1996) and pit stops (since 2011) come from its [database dump](https://github.com/jolpica/jolpica-f1/blob/main/docs/database_dumps.md), one file instead of thousands of requests.
2. **Load** them into a SQLite database. The [schema](../../src/racelab/schema.sql) enforces its own rules: unknown drivers, duplicate races and negative points are rejected.
3. **Apply the scoring rules of the time.** Until 1990 only a driver's best scores counted, and from 1967 to 1980 each part of the season was counted separately. For constructors, only the best car in each race counted until 1978. These rules are in the database.
4. **Check** the calculated season totals against the official standings, and recent finishing places against a second source.

## Checks

| Totals compared | Match |
|---|---|
| Drivers, 1950 to 2026 | 1,563 of 1,566 |
| Constructors, 1958 to 2026 | 675 of 690 |

**Second source.** Formula 1's live timing, through [OpenF1](https://openf1.org), agrees on the finishing place and laps of 1,902 of 1,904 entries in the 93 races from 2023 to 2026. The other two are the McLarens disqualified in Las Vegas in 2025, where one source gives their laps and the other does not. This check also caught three disqualified cars that had been loaded as finishers.

**Standings mismatches.** For every one before 1980, Wikipedia agrees with the calculated total:

| Season | Name | Source says | Calculated | Why |
|---|---|---|---|---|
| 1967 | Jack Brabham | 48 | 46 | The source includes his 2 dropped points. [Wikipedia](https://en.wikipedia.org/wiki/1967_Formula_One_season) gives 46. |
| 1977 | Niki Lauda | 70 | 72 | The source's own race results add up to 72, as on [Wikipedia](https://en.wikipedia.org/wiki/1977_Formula_One_season). |
| 1977 | Carlos Reutemann | 41 | 42 | As above, with 42. |
| 1961, 1967, 1969 to 1974, 1977 | 13 constructor totals | See [the list](results/mismatches.csv) | Up to 11 points apart | Some include dropped points or use the drivers' scale. The rest do not add up from the race results. Wikipedia gives the calculated total for all 13, such as 95 for [Ferrari in 1977](https://en.wikipedia.org/wiki/1977_Formula_One_season). |
| 2007 | McLaren | 0 | 218 | Excluded from the constructors' championship. |
| 2020 | Racing Point | 195 | 210 | Docked 15 points. |

One rule was found through these checks. Three drivers scored with two shared cars in a single race, and the source's totals only match if the better score alone counts. For Farina and Trintignant in 1955, [Wikipedia](https://en.wikipedia.org/wiki/1955_Formula_One_season) counts both scores instead, so sources disagree there.

## Limits

- Qualifying data starts in 1994, lap times in 1996 and pit stops in 2011. The source has nothing earlier.
- The second source starts in 2023, so older race results are checked only through the points they add up to.
- Lap counts agree between the lap times and the results for 99% of cars. The rest differ by a lap or more.
- Pit lane times of a minute or more are left out of the stops above, because they include red flags and repairs.
- A car can be classified without reaching the flag, so "classified" is not quite the same as "finished".

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run makes about 550 requests to Jolpica, which allows 500 an hour, so it pauses and can take over an hour. The second source adds about 100 to OpenF1. The database is then in `data/f1.sqlite`. It is not in the repository.

Data: [OpenF1](https://openf1.org) and [Jolpica F1](https://github.com/jolpica/jolpica-f1), both [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The tables in `results` are derived from them and carry the same licence.
