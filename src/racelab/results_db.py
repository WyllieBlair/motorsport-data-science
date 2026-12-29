"""Build a SQLite database of every Formula 1 season from the Jolpica API."""

import sqlite3
from pathlib import Path

from racelab.jolpica import pages

DATABASE = Path(__file__).parents[2] / "data" / "f1.sqlite"
SCHEMA = Path(__file__).with_name("schema.sql")

# How many of a driver's scores counted: (year, first round, last round, counted).
# "None" as the last round means the end of the season. From 1991 every score counts.
SCORING_RULES = [
    *[(year, 1, None, 4) for year in range(1950, 1954)],
    *[(year, 1, None, 5) for year in range(1954, 1958)],
    (1958, 1, None, 6), (1959, 1, None, 5), (1960, 1, None, 6),
    (1961, 1, None, 5), (1962, 1, None, 5),
    *[(year, 1, None, 6) for year in range(1963, 1966)],
    (1966, 1, None, 5),
    (1967, 1, 6, 5), (1967, 7, None, 4),
    (1968, 1, 6, 5), (1968, 7, None, 5),
    (1969, 1, 6, 5), (1969, 7, None, 4),
    (1970, 1, 7, 6), (1970, 8, None, 5),
    (1971, 1, 6, 5), (1971, 7, None, 4),
    (1972, 1, 6, 5), (1972, 7, None, 5),
    (1973, 1, 8, 7), (1973, 9, None, 6),
    (1974, 1, 8, 7), (1974, 9, None, 6),
    (1975, 1, 8, 7), (1975, 9, None, 5),
    (1976, 1, 8, 7), (1976, 9, None, 7),
    (1977, 1, 9, 8), (1977, 10, None, 7),
    (1978, 1, 8, 7), (1978, 9, None, 7),
    (1979, 1, 7, 4), (1979, 8, None, 4),
    (1980, 1, 7, 5), (1980, 8, None, 5),
    *[(year, 1, None, 11) for year in range(1981, 1991)],
]


def number(value, kind=int):
    return None if value in (None, "") else kind(value)


def seconds(text: str | None) -> float | None:
    """A lap time such as 1:23.456 in seconds."""
    if not text:
        return None
    minutes, _, rest = text.rpartition(":")
    return round(60 * int(minutes or 0) + float(rest), 3)


def races_in(endpoint: str, field: str):
    """Every (race, row) pair. One race can be split between two pages."""
    for page in pages(endpoint):
        for race in page["RaceTable"]["Races"]:
            for row in race[field]:
                yield (int(race["season"]), int(race["round"])), row


def insert(db: sqlite3.Connection, table: str, rows) -> None:
    rows = list(rows)
    if rows:
        db.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * len(rows[0]))})", rows)


def create(path: Path | str) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA.read_text(encoding="utf-8"))
    return db


def load(db: sqlite3.Connection) -> None:
    """Fill the tables. Fails if the source has duplicates or missing drivers."""
    listing = [(page, race) for page in pages("races") for race in page["RaceTable"]["Races"]]
    circuits = [c for page in pages("circuits") for c in page["CircuitTable"]["Circuits"]]
    insert(db, "circuits", ((c["circuitId"], c["circuitName"], c["Location"]["locality"],
                             c["Location"]["country"]) for c in circuits))
    keys = {}
    for _, race in listing:
        keys[int(race["season"]), int(race["round"])] = len(keys) + 1
    insert(db, "races", ((keys[int(r["season"]), int(r["round"])], int(r["season"]), int(r["round"]),
                          r["raceName"], r["date"], r["Circuit"]["circuitId"]) for _, r in listing))
    people = [d for page in pages("drivers") for d in page["DriverTable"]["Drivers"]]
    insert(db, "drivers", ((d["driverId"], f"{d['givenName']} {d['familyName']}", d.get("nationality"))
                           for d in people))
    teams = [c for page in pages("constructors") for c in page["ConstructorTable"]["Constructors"]]
    insert(db, "constructors", ((c["constructorId"], c["name"], c.get("nationality")) for c in teams))

    def result_rows():
        for endpoint, field, session in (("results", "Results", "race"),
                                         ("sprint", "SprintResults", "sprint")):
            for key, r in races_in(endpoint, field):
                yield (None, keys[key], session, r["Driver"]["driverId"],
                       r["Constructor"]["constructorId"], r.get("number"), number(r.get("grid")),
                       int(r["position"]), int(r["positionText"].isdigit()), float(r["points"]),
                       int(r["laps"]), r["status"])
    insert(db, "results", result_rows())
    insert(db, "qualifying", (
        (keys[key], q["Driver"]["driverId"], q["Constructor"]["constructorId"], int(q["position"]),
         seconds(q.get("Q1")), seconds(q.get("Q2")), seconds(q.get("Q3")))
        for key, q in races_in("qualifying", "QualifyingResults")))

    last_round = dict(db.execute("SELECT year, MAX(round) FROM races GROUP BY year"))
    insert(db, "scoring_rules", ((year, first, last or last_round[year], counted)
                                 for year, first, last, counted in SCORING_RULES if year in last_round))
    for table, kind, first in (("driver_standings", "Driver", 1950),
                               ("constructor_standings", "Constructor", 1958)):
        for year in sorted(y for y in last_round if y >= first):
            for page in pages(f"{year}/{table.replace('_', '')}"):
                for standings in page["StandingsTable"]["StandingsLists"]:
                    insert(db, table, ((year, s[kind][f"{kind.lower()}Id"], number(s.get("position")),
                                        float(s["points"]), int(s["wins"]))
                                       for s in standings[f"{kind}Standings"]))
    db.commit()


def build(path: Path = DATABASE) -> sqlite3.Connection:
    """Build the database from scratch, replacing any earlier copy."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.unlink(missing_ok=True)
    db = create(partial)
    load(db)
    db.close()
    partial.replace(path)
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    return db
