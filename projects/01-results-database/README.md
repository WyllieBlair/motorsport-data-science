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

**Second source.** Formula 1's live timing, through [OpenF1](https://openf1.org), agrees on the finishing place and laps of 1,902 of 1,904 entries in the 93 races from 2023 to 2026. The other two are the McLarens disqualified in Las Vegas in 2025, where one source gives their laps and the other does not.

**Standings mismatches.** For every one before 1980, Wikipedia agrees with the calculated total:

| Season | Name | Source says | Calculated | Why |
|---|---|---|---|---|
| 1967 | Jack Brabham | 48 | 46 | The source includes his 2 dropped points. [Wikipedia](https://en.wikipedia.org/wiki/1967_Formula_One_season) gives 46. |
| 1977 | Niki Lauda | 70 | 72 | The source's own race results add up to 72, as on [Wikipedia](https://en.wikipedia.org/wiki/1977_Formula_One_season). |
| 1977 | Carlos Reutemann | 41 | 42 | As above, with 42. |
| 1961, 1967, 1969 to 1974, 1977 | 13 constructor totals | See [the list](results/mismatches.csv) | Up to 11 points apart | Some include dropped points or use the drivers' scale. The rest do not add up from the race results. Wikipedia gives the calculated total for all 13, such as 95 for [Ferrari in 1977](https://en.wikipedia.org/wiki/1977_Formula_One_season). |
| 2007 | McLaren | 0 | 218 | Excluded from the constructors' championship. |
| 2020 | Racing Point | 195 | 210 | Docked 15 points. |

## Lap by lap timing, checked on the way in

Results say who won. The strategy projects need every lap, tyre and pit visit, and that source has mistakes in it. So lap timing has its own SQLite store, with 104,280 laps from 93 races since 2023, and nothing goes in without being checked.

- **All or nothing.** A session is loaded in one transaction. If any row breaks a rule, the earlier copy stays as it was.
- **Only what changed.** Each answer from the source is remembered by its fingerprint, so an unchanged session is skipped. A session is asked for again for a week, in case the source corrects it. If the source loses data it had before, the store keeps its copy.
- **Problems are kept with the data.** Each check writes what it found into a table, and can put a session on hold so that new forecasts leave it out.

What the checks found in 93 races:

| Check | Found | Races | What it means |
|---|---|---|---|
| A lap with no time for when it ended | 520 | 32 | 465 are from Miami in 2025, which is on hold |
| Went through the pit lane on the same tyres | 258 | 27 | Not a pit stop, although the source lists it like one |
| A lap that doesn't start when the last one ended | 100 | 16 | At Suzuka in 2024, lap 1 is given the restart's time for 18 cars, 28 minutes late |
| No pit lane visits at all | 6 | 6 | Early 2023, so stops come from the tyre records |
| Tyres missing, or stints that overlap or leave a gap | 6 | 4 | One or two cars in each |

The store also holds qualifying laps, with car data for the fastest lap of each session. In 92 sessions with timing, the speed reading had stuck for over four seconds on two of those laps: Suzuka and Monza in 2026. The source has no laps for qualifying at Baku in 2025, so that session is on hold.

The checks report problems and don't repair them, so nothing changes behind a published result. Read through the store, all 93 races give the same laps, tyres, stops and flags as the source, and the [control room](../23-control-room/README.md)'s 40-race test comes out identical, digit for digit.

## How I built it

1. **Schema first.** I wrote the tables and their rules before loading anything. The database itself refuses a result with an unknown driver or negative points, so bad data stops the build instead of slipping through.
2. **One row for each driver in each car.** In the 1950s drivers could share a car, or drive several in one race. A simpler table with one row per driver would have lost points.
3. **Scoring rules as data.** Each season has rows saying which rounds they cover and how many scores counted. One query can then total any season, with no special code for each era.
4. **One SQL file per question,** so every answer on this page can be read and run on its own.
5. **Tests on tiny seasons with known answers.** One is 1988 in miniature, where Prost scores more points but Senna takes the title.

## Problems I ran into

### Lap times needed thousands of requests

The API allows 500 requests an hour, and 640,000 lap times at 100 to a page would have needed over 6,000. I looked for another route and found that the same source publishes its whole database as one 15 MB file. Lap times and pit stops now come from that file. Results still come from the API, with every page saved, so a rebuild makes no new requests.

### Three disqualified cars were counted as finishers

The source gives some disqualified cars a finishing number, and my loader trusted it. Rebuilding the points could not reveal this, because a disqualified car scores nothing either way. It only showed up when I compared 93 races with a second source. The loader now also reads each car's status, and a test covers it.

### Some 1950s totals would not add up

Three drivers came out with too many points. Each had scored with two shared cars in a single race, and the source's totals only match if the better score alone counts. That rule is now in the database. For Farina and Trintignant in 1955, [Wikipedia](https://en.wikipedia.org/wiki/1955_Formula_One_season) counts both scores instead, so sources disagree there.

## Limits

- Qualifying data starts in 1994, lap times in 1996 and pit stops in 2011. The source has nothing earlier.
- The second source starts in 2023, so older race results are checked only through the points they add up to.
- Lap counts agree between the lap times and the results for 99% of cars. The rest differ by a lap or more.
- Pit lane times of a minute or more are left out of the stops above, because they include red flags and repairs.
- A car can be classified without reaching the flag, so "classified" is not quite the same as "finished".

## Sources

- [Jolpica F1](https://github.com/jolpica/jolpica-f1): race results since 1950, the successor to the Ergast API.
- Wikipedia, [List of Formula One World Championship points scoring systems](https://en.wikipedia.org/wiki/List_of_Formula_One_World_Championship_points_scoring_systems): dropped scores to 1990, and one car per constructor to 1978.
- [OpenF1](https://openf1.org/docs): timing, tyres and car data, sampled about 3.7 times a second, from 2023 on.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
python check_timing.py   # the timing store and its checks, about 30 minutes the first time
```

The first run makes about 550 requests to Jolpica, which allows 500 an hour, so it pauses and can take over an hour. The second source adds about 100 to OpenF1. The database is then in `data/f1.sqlite`. It is not in the repository. The timing store is in `data/timing.sqlite`, with its [schema](../../src/racelab/timing.sql) and [loader](../../src/racelab/timing.py) in the shared code.

Data: [OpenF1](https://openf1.org) and [Jolpica F1](https://github.com/jolpica/jolpica-f1), both [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The tables in `results` are derived from them and carry the same licence.
