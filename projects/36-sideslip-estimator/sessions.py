"""Which of the author's own iRacing laps are used, and for what. Decided before any test lap was scored.

The first choice for Suzuka, 27 May, was swapped because Garage 61 no longer had its telemetry.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError

import pandas as pd

from racelab import garage61, sideslip
from racelab.driving import FEWEST, SLOW_LAP

CAR = "911 Cup (992.2)"
LAPS = 4  # quickest laps of each session
DAMP = 10  # Garage 61's track wetness, in percent
LIST = garage61.CACHE / "sideslip-laps.json"  # the laps chosen, so that the list is asked for once

# Name: (Garage 61's track number, date, raining)
LEARN = {"Sebring": (35, "2026-02-19", False), "Road Atlanta": (40, "2026-01-20", False),
         "Interlagos": (67, "2026-08-18", False), "Hockenheim, rain": (171, "2026-02-24", True)}
CHECK = {"Watkins Glen": (324, "2026-07-23", False), "Hockenheim": (171, "2026-02-26", False)}
TEST = {"Zandvoort": (409, "2026-05-28", False), "Red Bull Ring": (253, "2026-04-30", False),
        "Suzuka": (57, "2026-04-02", False), "Phillip Island": (125, "2026-03-26", False),
        "Nürburgring": (66, "2026-12-04", False), "Road America": (514, "2026-11-13", False),
        "Hockenheim, rain in February": (171, "2026-02-26", True),
        "Hockenheim, rain in August": (171, "2026-08-18", True)}


def choose() -> dict[str, list[list]]:
    """Ids and times of the quickest laps in the quickest session of each day."""
    if LIST.exists():
        return json.loads(LIST.read_text())
    wanted = LEARN | CHECK | TEST
    numbers = sorted({track for track, _, _ in wanted.values()})
    car = ",".join(map(str, garage61.find("cars", CAR)))
    found = []
    for number in numbers:  # one circuit at a time, because the service cuts long answers short
        found += json.loads(garage61.request("laps", tracks=number, cars=car, drivers="me", group="none", lapTypes=1,
                                             unclean="true"))["items"]
    chosen = {}
    for name, (track, date, rain) in wanted.items():
        sessions = {}
        for lap in found:
            if (lap["track"]["id"] == track and lap["startTime"][:10] == date and lap["canViewTelemetry"]
                    and (lap["trackWetness"] > DAMP) == rain and not any(lap.get(flag) for flag in garage61.PARTIAL)):
                sessions.setdefault((lap["event"], lap["session"]), []).append((lap["lapTime"], lap["id"]))
        usable = [sorted(laps) for laps in sessions.values()
                  if sum(seconds <= SLOW_LAP * min(laps)[0] for seconds, _ in laps) >= FEWEST]
        if not usable:
            raise ValueError(f"No usable session at {name} on {date}")
        chosen[name] = [[number, seconds] for seconds, number in min(usable)]
    LIST.parent.mkdir(parents=True, exist_ok=True)
    LIST.write_text(json.dumps(chosen))
    return chosen


def files(laps: list[list]) -> list[tuple]:
    """The quickest few laps whose telemetry Garage 61 still has."""
    out = []
    for number, seconds in laps:
        try:
            out.append((garage61.download(number), seconds))
        except HTTPError as error:
            if error.code != 404:
                raise
        if len(out) == LAPS:
            return out
    raise ValueError("Too few laps with telemetry")


def load(names) -> dict[str, list[pd.DataFrame]]:
    chosen = choose()
    found = {name: files(chosen[name]) for name in names}
    with ThreadPoolExecutor() as pool:
        return {name: list(pool.map(lambda pair: sideslip.read(*pair), pairs)) for name, pairs in found.items()}
