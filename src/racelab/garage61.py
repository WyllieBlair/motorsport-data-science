"""The driver's own iRacing laps from the Garage 61 API, cached in data/garage61.

The API needs an application approved for the driving_data permission. Its access
token is read from GARAGE61_TOKEN and must never be committed. Where a proxy adds
the token to each request instead, leave the variable unset.

Laps are only ever requested for the token's own user, never for teammates.
"""

import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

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


def fetch(track: str, car: str, limit: int = 30) -> dict[Path, float]:
    """Download the driver's full laps from their latest session, with each lap's time in seconds.

    One session only, so the laps share a track state and weather. Laps
    marked not clean are kept, because `driving` leaves out slow
    laps, and any corner where the car left the circuit.
    """
    found = json.loads(request(
        "laps", tracks=",".join(map(str, find("tracks", track))), cars=",".join(map(str, find("cars", car))),
        drivers="me", group="none", lapTypes=1, unclean="true"))["items"]
    laps = [lap for lap in found if lap["canViewTelemetry"] and not any(lap.get(flag) for flag in PARTIAL)]
    if not laps:
        raise ValueError(f"No full laps with telemetry for {car} at {track}")
    latest = max(laps, key=lambda lap: lap["startTime"])
    where = [lap for lap in laps if all(lap[k] == latest[k] for k in ("event", "session", "track", "car"))]
    paths = {}
    for lap in sorted(where, key=lambda lap: lap["startTime"])[-limit:]:
        path = CACHE / f"{lap['id']}.csv"
        if not path.exists():
            body = request(f"laps/{lap['id']}/csv")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            time.sleep(1)
        paths[path] = lap["lapTime"]
    return paths
