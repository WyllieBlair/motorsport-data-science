"""Save what the lap comparison page needs to place F1 laps, for every qualifying session of a season.

Each file in docs/lap-comparison/circuits/ holds the line that every lap of a session is
measured along and where the timing lines cross it, not the laps themselves. check.mjs then
measures how far the comparison can be trusted.
"""

import argparse
import json
from pathlib import Path
from urllib.error import HTTPError

import numpy as np

from racelab import openf1, telemetry

OUT = Path(__file__).parents[3] / "docs" / "lap-comparison" / "circuits"
STEP = 5  # metres between saved points


def moving(lap: telemetry.Lap) -> bool:
    """Whether the position feed kept up all lap, rather than repeating one place."""
    place = lap.position[lap.position["Time"].between(0, lap.duration)]
    held = place.groupby((place["X"] != place["X"].shift()).cumsum())["Time"]
    return (held.max() - held.min()).max() <= telemetry.FROZEN


def saved(session: telemetry.Session, wet: bool) -> dict:
    line = session.reference
    n = round(line.length / STEP)
    at = np.arange(n) * line.length / n
    closed = np.vstack([line.points, line.points[:1]])
    points = np.column_stack([np.interp(at, np.r_[line.s, line.length], c) for c in closed.T])
    return {"length": round(line.length, 2), "lines": np.round(session.lines, 2).tolist(), "wet": wet,
            "points": np.round(points, 1).tolist()}


def main(years: list[int]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    index = []
    for year in years:
        sessions = openf1.get("sessions", year=year, session_name="Qualifying")
        for row in sessions[~sessions["is_cancelled"].astype(bool)].itertuples():
            name = row.circuit_short_name
            try:
                laps, _ = telemetry.fetch_session(year, name)
            except HTTPError as error:
                if error.code != 404:  # OpenF1's answer when it has no lap times for a session
                    raise
                print(f"{year} {name}: left out, OpenF1 has no lap times")
                continue
            laps = [lap for lap in laps if moving(lap)]
            if len(laps) < telemetry.MIN_LAPS:
                print(f"{year} {name}: left out, only {len(laps)} complete laps")
                continue
            session = telemetry.rebuild(laps)
            wet = not telemetry.usable(laps)
            (OUT / f"{row.session_key}.json").write_text(json.dumps(saved(session, wet), separators=(",", ":")))
            index.append({"key": int(row.session_key), "year": year, "name": name})
            print(f"{year} {name}: {len(laps)} laps, sector lines within {np.sqrt((session.check**2).mean()):.3f} s")
    (OUT / "index.json").write_text(json.dumps(index, separators=(",", ":")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--years", type=int, nargs="+", default=[2025, 2026])
    main(parser.parse_args().years)
