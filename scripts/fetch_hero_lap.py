"""Save the lap drawn on the homepage: the pole lap at Spa in 2026.

Writes scripts/templates/hero-lap.json, which build_site.py turns into the
drawing. Run it again only to change the lap.
"""

import json
from pathlib import Path

import numpy as np

from racelab.openf1 import get, seconds, session_key

YEAR, CIRCUIT, NAME = 2026, "Spa-Francorchamps", "Spa"
TURN = 75  # degrees to rotate the circuit, for a wide drawing
STEPS = 260
OUT = Path(__file__).parent / "templates" / "hero-lap.json"


def lap_samples(endpoint: str, key: int, driver: int):
    """A driver's samples for the whole session, without empty readings."""
    rows = get(endpoint, session_key=key, driver_number=driver)
    return rows.assign(Time=seconds(rows["date"])).sort_values("Time").drop_duplicates("Time")


def clock_offset(place, car, start: float, end: float) -> float:
    """Seconds to add to the position clock so its speed matches the speed trace."""
    times = np.arange(start, end, 0.1)
    x, y = (np.interp(times, place["Time"], place[axis] / 10) for axis in "xy")
    speed = np.convolve(np.hypot(np.gradient(x, times), np.gradient(y, times)) * 3.6, np.ones(5) / 5, "same")
    shifts = np.arange(-1.5, 1.55, 0.05)
    errors = [np.median(np.abs(speed - np.interp(times + s, car["Time"], car["speed"]))) for s in shifts]
    return float(shifts[int(np.argmin(errors))])


def main() -> None:
    key = session_key(YEAR, CIRCUIT, "Qualifying")
    result = get("session_result", session_key=key)
    driver = int(result.loc[result["position"] == 1, "driver_number"].iloc[0])
    laps = get("laps", session_key=key, driver_number=driver)
    lap = laps.loc[laps["lap_duration"].idxmin()]
    names = get("drivers", session_key=key, driver_number=driver).iloc[0]
    start = float(seconds(laps["date_start"])[lap.name])
    end = start + lap["lap_duration"]

    place, car = lap_samples("location", key, driver), lap_samples("car_data", key, driver)
    readings = car[car["Time"].between(start, end)]
    changes = readings.loc[readings[["speed", "rpm"]].diff().any(axis=1), "Time"]
    if (stuck := np.diff([start, *changes, end]).max()) > 2:
        raise ValueError(f"The speed reading freezes for {stuck:.0f} s in this lap: choose another")

    offset = clock_offset(place, car, start, end)
    times = np.linspace(start, end, STEPS + 1)
    x, y = (np.interp(times - offset, place["Time"], place[axis] / 10) for axis in "xy")
    turn = np.radians(TURN)
    x, y = x * np.cos(turn) - y * np.sin(turn), x * np.sin(turn) + y * np.cos(turn)
    gear = car["n_gear"].to_numpy()[np.searchsorted(car["Time"], times) - 1]
    OUT.write_text(json.dumps({
        "driver": names["full_name"].title(), "circuit": NAME, "year": YEAR,
        "seconds": float(lap["lap_duration"]),
        "x": x.round().astype(int).tolist(), "y": y.round().astype(int).tolist(),
        "speed": np.interp(times, car["Time"], car["speed"]).round().astype(int).tolist(),
        "gear": gear.tolist(),
    }), encoding="utf-8")
    print(f"Saved {names['full_name']} at {CIRCUIT}: {lap['lap_duration']} s, clocks {offset:+.2f} s apart")


if __name__ == "__main__":
    main()
