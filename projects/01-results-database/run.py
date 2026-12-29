"""Build the database, check it against the official standings and answer the questions.

Usage: python run.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from racelab.openf1 import get
from racelab.results_db import build

HERE = Path(__file__).parent
SITE_FIGURE = HERE.parents[1] / "docs" / "assets" / "results-database.png"
INK, MUTED, TEAL, SUNSET = "#001F27", "#5a636d", "#025F73", "#F2A61A"

COMPARE = """
SELECT s.year, d.name, s.position, s.points AS official, COALESCE(p.counted_points, 0) AS calculated
FROM driver_standings s
JOIN drivers d USING (driver_id)
LEFT JOIN season_points p ON p.year = s.year AND p.driver_id = s.driver_id
UNION ALL
SELECT p.year, d.name, NULL, NULL, p.counted_points
FROM season_points p JOIN drivers d USING (driver_id)
WHERE p.counted_points > 0
  AND NOT EXISTS (SELECT 1 FROM driver_standings s WHERE s.year = p.year AND s.driver_id = p.driver_id)
"""


COMPARE_TEAMS = """
SELECT s.year, c.name, s.position, s.points AS official, COALESCE(p.counted_points, 0) AS calculated
FROM constructor_standings s
JOIN constructors c USING (constructor_id)
LEFT JOIN constructor_points p USING (year, constructor_id)
"""
FINISHES = """
SELECT r.year, r.name AS race, r.date, d.name, CAST(x.car_number AS INTEGER) AS driver_number,
       CASE WHEN x.classified THEN x.position END AS position, x.laps
FROM results x JOIN races r USING (race_id) JOIN drivers d USING (driver_id)
WHERE x.session = 'race' AND r.year >= 2023
"""


def mismatches(check: pd.DataFrame, label: str) -> pd.DataFrame:
    scorers = check[(check["official"] != 0) | (check["calculated"] != 0)]
    # Early scores include thirds and sevenths of a point, which the source rounds.
    wrong = scorers[~((scorers["official"] - scorers["calculated"]).abs() < 0.02)]
    print(f"\n{label}: {len(scorers) - len(wrong)} of {len(scorers)} season totals match")
    print(wrong.to_string(index=False))
    return wrong.round(2)


def second_source(db) -> pd.DataFrame:
    """Compare finishing places and laps with OpenF1, which records Formula 1's live timing."""
    ours = pd.read_sql(FINISHES, db, parse_dates="date")
    rows = []
    for year in sorted(ours["year"].unique()):
        sessions = get("sessions", year=int(year), session_name="Race")
        for session in sessions[~sessions["is_cancelled"].astype(bool)].itertuples():
            # Night races can fall on the next day in universal time.
            away = (ours["date"] - pd.Timestamp(session.date_start[:10])).abs()
            theirs = get("session_result", session_key=session.session_key)
            theirs = theirs[["driver_number", "position", "number_of_laps"]]
            rows.append(ours[away <= pd.Timedelta(days=1)].merge(theirs, on="driver_number", how="outer",
                                                                 suffixes=("", "_openf1")))
    both = pd.concat(rows, ignore_index=True)
    same = (both["position"].fillna(0) == both["position_openf1"].fillna(0)) & (
        both["laps"].fillna(0) == both["number_of_laps"].fillna(0))
    print(f"\nSecond source, {len(rows)} races: {same.sum()} of {len(both)} results match")
    print(both[~same].to_string(index=False))
    return both[~same].drop(columns="date")


def plot(titles: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(1, len(titles), figsize=(8, 3.9), layout="constrained")
    for ax, row in zip(axes, titles.itertuples()):
        names = [row.champion, row.most_points_scored_by]
        counted = [row.champion_counted, row.their_counted]
        total = [row.champion_total, row.their_total]
        ax.bar(names, counted, color=TEAL, width=0.6, label="Counted")
        dropped = [t - c for t, c in zip(total, counted)]
        ax.bar(names, dropped, bottom=counted, color=SUNSET, width=0.6, label="Dropped")
        for i, (c, t, lost) in enumerate(zip(counted, total, dropped)):
            ax.text(i, c / 2, f"{c:.0f}", ha="center", va="center", color="white", fontweight="bold")
            if lost:
                ax.text(i, t, f"{lost:.0f} dropped", ha="center", va="bottom", color=INK)
        ax.set_title(f"{row.year}: {row.champion.split()[-1]} champion", loc="left", fontsize=12,
                     fontweight="bold", color=INK)
        ax.set_ylim(0, max(total) * 1.12)
        ax.spines[:].set_visible(False)
        ax.grid(axis="y", color="#e3e7ea", lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, colors=INK)
    axes[0].set_ylabel("Championship points", color=MUTED)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def main() -> None:
    results = HERE / "results"
    results.mkdir(exist_ok=True)
    db = build()

    tables = ["races", "drivers", "constructors", "circuits", "results", "qualifying", "lap_times", "pit_stops",
              "driver_standings", "constructor_standings"]
    for table in tables:
        print(f"{table:22} {db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]:>6}")

    wrong = [mismatches(pd.read_sql(COMPARE, db), "Drivers"),
             mismatches(pd.read_sql(COMPARE_TEAMS, db), "Constructors")]
    pd.concat(wrong).to_csv(results / "mismatches.csv", index=False)
    second_source(db).to_csv(results / "second-source.csv", index=False)

    for query in sorted((HERE / "queries").glob("*.sql")):
        answer = pd.read_sql(query.read_text(encoding="utf-8"), db)
        answer.to_csv(results / f"{query.stem}.csv", index=False)
        if query.stem.startswith("1-"):
            plot(answer, SITE_FIGURE)
        print(f"\n{query.stem}\n{answer.to_string(index=False)}")


if __name__ == "__main__":
    main()
