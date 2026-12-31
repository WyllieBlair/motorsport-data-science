"""Download the races that run.mjs needs, at a pace within OpenF1's free limit.

This takes about 20 minutes the first time and nothing after that.
"""

import time
from urllib.error import HTTPError

from racelab import openf1

YEARS = (2023, 2024, 2025, 2026)
ENDPOINTS = ("laps", "stints", "drivers", "pit", "race_control")
SPACING = 2.1  # seconds between requests: the limit is 30 a minute


def main() -> None:
    for year in YEARS:
        races = openf1.get("sessions", year=year, session_name="Race")
        if "is_cancelled" in races:
            races = races[~races["is_cancelled"].eq(True)]
        for race in races.itertuples():
            for endpoint in ENDPOINTS:
                if (openf1.CACHE / f"{endpoint}-session_key={race.session_key}.json").exists():
                    continue
                try:
                    openf1.get(endpoint, session_key=race.session_key)
                except HTTPError as error:
                    if error.code != 404:  # some early races have no pit data
                        raise
                time.sleep(SPACING)
            print(year, race.circuit_short_name)


if __name__ == "__main__":
    main()
