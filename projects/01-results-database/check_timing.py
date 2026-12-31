"""Load every race and qualifying session since 2023 into the timing store, and report what its checks found.

Usage: python check_timing.py [--no-update]
Writes results/timing-checks.csv and results/timing-held.csv.
"""

import sys
from pathlib import Path

import pandas as pd

from racelab import openf1, timing

RESULTS = Path(__file__).parent / "results"
CHECKS = """
SELECT fault, COUNT(*) AS found, COUNT(DISTINCT session_key) AS sessions, SUM(hold) AS sessions_held
FROM faults GROUP BY fault ORDER BY found DESC
"""
HELD = """
SELECT s.year, s.circuit, s.kind, f.fault, f.detail FROM faults f JOIN sessions s USING (session_key)
WHERE f.hold ORDER BY s.started
"""
SIZES = """
SELECT kind, COUNT(*) AS sessions, (SELECT COUNT(*) FROM laps l JOIN sessions t USING (session_key) WHERE t.kind = s.kind) AS laps
FROM sessions s GROUP BY kind
"""


def same_as_source(db) -> tuple[int, int]:
    """How many races give the same laps, tyres, stops and flags as reading the source directly."""
    races = db.execute("""SELECT session_key, year, circuit FROM sessions s WHERE kind = 'Race'
        AND EXISTS (SELECT 1 FROM laps l WHERE l.session_key = s.session_key)""").fetchall()
    order, same = ["Driver", "LapNumber", "Stint"], 0
    for key, year, circuit in races:
        ours, theirs = (t.sort_values(order).reset_index(drop=True)
                        for t in (timing.race_laps(db, key), openf1.race_laps(year, circuit)))
        try:
            pd.testing.assert_frame_equal(ours, theirs, check_dtype=False, rtol=0, atol=0.001)
            same += 1
        except AssertionError as difference:
            print(year, circuit, difference)
    return same, len(races)


def main() -> None:
    db = timing.connect()
    if "--no-update" not in sys.argv:
        print(timing.update(db, timing.YEARS))
    print(pd.read_sql(SIZES, db).to_string(index=False))
    for name, query in {"timing-checks": CHECKS, "timing-held": HELD}.items():
        table = pd.read_sql(query, db)
        table.to_csv(RESULTS / f"{name}.csv", index=False)
        print(f"\n{table.to_string(index=False)}")
    print("\nRaces the same as the source: {} of {}".format(*same_as_source(db)))


if __name__ == "__main__":
    main()
