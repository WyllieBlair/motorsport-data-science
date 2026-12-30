"""The driver's own iRacing laps from the Garage 61 API, cached in data/garage61.

The API needs an application approved for the driving_data permission. Its access
token is read from GARAGE61_TOKEN and must never be committed. Where a proxy adds
the token to each request instead, leave the variable unset.

Laps are only ever requested for the token's own user, never for teammates.
"""

import json
import os
import re
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from racelab.driving import FEWEST, SLOW_LAP

API = "https://garage61.net/api/v1"
CACHE = Path(__file__).parents[2] / "data" / "garage61"
TRIES = 4
PARTIAL = ("incomplete", "missing", "discontinuity", "pitlane", "pitIn", "pitOut")  # flags on unusable laps
LONGEST_WAIT = 120  # seconds: beyond this, stop rather than hang


def request(path: str, **params) -> bytes:
    query = f"?{urlencode(params)}" if params else ""
    call = Request(f"{API}/{path}{query}", headers={"User-Agent": "racelab"})
    # Unredirected, so the token can never follow a redirect to another site.
    call.add_unredirected_header("Authorization", f"Bearer {os.environ.get('GARAGE61_TOKEN', 'added-by-proxy')}")
    for attempt in range(TRIES):
        try:
            with urlopen(call, timeout=60) as response:
                return response.read()
        except HTTPError as error:
            if error.code in (401, 403):
                raise PermissionError(
                    "Garage 61 refused the request: check GARAGE61_TOKEN, and that the application "
                    "has the driving_data permission") from error
            wait = int(error.headers.get("Retry-After") or 30)
            if error.code != 429 or attempt == TRIES - 1 or wait > LONGEST_WAIT:
                raise
            time.sleep(wait + 1)
    raise AssertionError("unreachable")


def find(kind: str, name: str) -> list[int]:
    """Ids of the iRacing tracks or cars whose name contains the text."""
    items = json.loads(request(kind))["items"]
    match = [i for i in items if i["platform"] == "iracing"
             and name.lower() in f"{i['name']} {i.get('variant', '')}".lower()]
    if not match:
        raise ValueError(f"No iRacing {kind} matching {name!r}")
    return [i["id"] for i in match]


def fetch(track: str, car: str, sessions: int = 3) -> list[dict]:
    """The driver's laps from their quickest sessions, each with its files, lap times and conditions.

    Each session stays separate, because laps are only compared where track state and
    weather match. Laps marked not clean are kept, because `driving` leaves out slow
    laps, and any corner where the car left the circuit.
    """
    found = json.loads(request(
        "laps", tracks=",".join(map(str, find("tracks", track))), cars=",".join(map(str, find("cars", car))),
        drivers="me", group="none", lapTypes=1, unclean="true"))["items"]
    together = {}
    for lap in sorted(found, key=lambda lap: lap["startTime"]):
        if lap["canViewTelemetry"] and not any(lap.get(flag) for flag in PARTIAL):
            together.setdefault(tuple(str(lap[k]) for k in ("event", "session", "track", "car")), []).append(lap)
    chosen = []
    for laps in together.values():
        best = min(lap["lapTime"] for lap in laps)
        laps = [lap for lap in laps if lap["lapTime"] <= SLOW_LAP * best]
        if len(laps) >= FEWEST:
            chosen.append((best, laps))
    if not chosen:
        raise ValueError(f"No session with {FEWEST} good laps for {car} at {track}")
    return [{"Date": laps[0]["startTime"][:10],
             "Files": {download(lap["id"]): lap["lapTime"] for lap in laps},
             "Fuel": {CACHE / f"{lap['id']}.csv": lap.get("fuelLevel", float("nan")) for lap in laps},
             "TrackTemp": sum(lap.get("trackTemp", float("nan")) for lap in laps) / len(laps)}
            for _, laps in sorted(chosen, key=lambda pair: pair[0])[:sessions]]


def download(lap: str) -> Path:
    """The telemetry file of one lap, fetched once and then kept."""
    if not re.fullmatch(r"[\w-]+", str(lap)):  # it becomes a file name, so it must not lead to another folder
        raise ValueError(f"Garage 61 sent an unexpected lap id: {lap!r}")
    path = CACHE / f"{lap}.csv"
    if not path.exists():
        body = request(f"laps/{lap}/csv")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        time.sleep(1)
    return path
