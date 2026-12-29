"""Formula 1 results from the Jolpica API, cached in data/jolpica.

The data is licensed CC BY-NC-SA 4.0. The API allows 4 requests a second and 500
an hour, so a full download pauses when it reaches the hourly limit. Lap times
and pit stops would take thousands of requests, so they come from the free
database dump instead, which is one file and about two weeks behind.
"""

import json
import time
import zipfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pandas as pd

CACHE = Path(__file__).parents[2] / "data" / "jolpica"
API = "https://api.jolpi.ca/ergast/f1"
DUMP = "https://api.jolpi.ca/data/dumps/download/delayed/?dump_type=csv"
PAGE = 100
RETRIES = 8


def download(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "racelab/0.1.0"})
    for attempt in range(RETRIES):
        try:
            with urlopen(request, timeout=60) as response:
                return response.read()
        except HTTPError as error:
            if error.code != 429 or attempt == RETRIES - 1:
                raise
            time.sleep(int(error.headers.get("Retry-After") or 60 * (attempt + 1)))
    raise AssertionError("unreachable")


def pages(endpoint: str) -> list[dict]:
    """Every page of an endpoint, keeping local copies so reruns make no requests."""
    found, offset, total = [], 0, 1
    while offset < total:
        cached = CACHE / f"{endpoint.replace('/', '-')}-{offset}.json"
        if not cached.exists():
            body = download(f"{API}/{endpoint}.json?limit={PAGE}&offset={offset}")
            json.loads(body)
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(body)
            time.sleep(0.3)
        page = json.loads(cached.read_bytes())["MRData"]
        found.append(page)
        total = int(page["total"])
        offset += PAGE
    return found


def dump(table: str, columns: list[str]) -> pd.DataFrame:
    """Columns of one table in the database dump, which is downloaded once."""
    cached = CACHE / "dump.zip"
    if not cached.exists():
        body = download(DUMP)
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(body)
    with zipfile.ZipFile(cached) as archive, archive.open(f"formula_one_{table}.csv") as file:
        return pd.read_csv(file, usecols=columns)
