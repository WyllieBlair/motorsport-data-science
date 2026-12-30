"""Save one race and one pair of qualifying laps for the interactive pages.

OpenF1 is closed to free users while an F1 session is running. The pages then use
these files instead (docs/assets/openf1.js). OpenF1's data is CC BY-NC-SA 4.0.
"""

import json
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

API = "https://api.openf1.org/v1/"
OUT = Path(__file__).resolve().parents[1] / "docs" / "assets" / "saved"
YEAR, CIRCUIT, CAR = 2026, "Yas Marina Circuit", 16  # the race, and the one car with telemetry
QUALIFYING, PAIR, PART = 11276, (12, 3), 2  # shown first by the lap comparison: two drivers' laps in Q3
MARGIN = 5  # seconds either side of a lap, as in docs/lap-comparison/openf1.js

LAP = ["driver_number", "lap_number", "date_start", "lap_duration"]
SECTORS = ["duration_sector_1", "duration_sector_2", "duration_sector_3"]
DRIVER = ["driver_number", "full_name", "name_acronym", "team_name"]
FIELDS = {
    "stints": ["driver_number", "lap_start", "lap_end", "compound", "tyre_age_at_start"],
    "pit": ["driver_number", "lap_number", "date"],
    "race_control": ["date", "flag", "scope", "message"],
}
CAR_DATA = ["date", "speed", "rpm", "n_gear", "brake", "throttle"]


def get(path: str) -> list[dict]:
    time.sleep(0.5)  # three requests a second are allowed
    with urllib.request.urlopen(API + path) as response:
        return json.load(response)


def save(name: str, rows: list[dict], fields: list[str]) -> None:
    """Write rows as a table, which is far smaller than repeating every field's name."""
    table = {"fields": fields, "rows": [[row.get(field) for field in fields] for row in rows]}
    (OUT / f"{name}.json").write_text(json.dumps(table, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def window(driver: int, laps: list[dict], results: list[dict]) -> str:
    """The part of a query that asks for one driver's fastest lap in the chosen part of qualifying."""
    best = next(r["duration"][PART] for r in results if r["driver_number"] == driver)
    lap = next(x for x in laps if x["driver_number"] == driver and x["lap_duration"] and abs(x["lap_duration"] - best) < 0.0015)
    start = datetime.fromisoformat(lap["date_start"])
    after, before = ((start + timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] for s in (-MARGIN, best + MARGIN))
    return f"driver_number={driver}&date%3E={after}&date%3C={before}"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    race = next(s for s in get(f"sessions?year={YEAR}&session_name=Race") if s["circuit_short_name"] == CIRCUIT)
    key = race["session_key"]
    save("sessions", [race], ["session_key", "session_name", "circuit_short_name", "country_name", "date_end", "year", "is_cancelled"])
    save(f"laps-{key}", get(f"laps?session_key={key}"), LAP)
    save(f"drivers-{key}", get(f"drivers?session_key={key}"), DRIVER)
    for endpoint, fields in FIELDS.items():
        save(f"{endpoint}-{key}", get(f"{endpoint}?session_key={key}"), fields)
    telemetry = [r for r in get(f"car_data?session_key={key}&driver_number={CAR}") if r["rpm"]]  # not while parked
    save(f"car_data-{key}", telemetry, ["driver_number", *CAR_DATA])

    laps, results = get(f"laps?session_key={QUALIFYING}"), get(f"session_result?session_key={QUALIFYING}")
    save(f"laps-{QUALIFYING}", [x for x in laps if x["driver_number"] in PAIR], [*LAP, *SECTORS])
    save(f"session_result-{QUALIFYING}", [r for r in results if r["driver_number"] in PAIR], ["driver_number", "position", "duration"])
    save(f"drivers-{QUALIFYING}", [d for d in get(f"drivers?session_key={QUALIFYING}") if d["driver_number"] in PAIR], DRIVER)
    for endpoint, fields in (("car_data", CAR_DATA), ("location", ["date", "x", "y", "z"])):
        rows = [r for n in PAIR for r in get(f"{endpoint}?session_key={QUALIFYING}&{window(n, laps, results)}")]
        save(f"{endpoint}-{QUALIFYING}", rows, ["driver_number", *fields])


if __name__ == "__main__":
    main()
