"""Supercars Championship season tables from Wikipedia, cached in data/wikipedia.

Wikipedia's text is licensed CC BY-SA 4.0, so anything built from it must credit it.
"""

import re
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pandas as pd
from lxml import html

CACHE = Path(__file__).parents[2] / "data" / "wikipedia"
FIRST, LAST = 2003, 2026  # earlier seasons list points, not places
RETRIES = 6
CIRCUIT = re.compile(r"[A-Z]{2,5}\d?")  # how a round is labelled, such as BAT or SMP2
MAKERS = {"Manufacturer", "Make"}
STARTED = ["Ret", "NC", "DSQ", "EX"]  # started, but not classified
SHARED = 5  # this many pairs of drivers on the same place means they shared cars, as at Bathurst
SAME_DRIVER = {"Cameron Waters": "Cam Waters", "Anton De Pasquale": "Anton de Pasquale", "Matthew Payne": "Matt Payne",
               "William Brown": "Will Brown", "Steve Ellery": "Steven Ellery",
               "Lachlan Dalton": "Lochie Dalton"}
# One name for each team through its changes of sponsor and owner
SAME_TEAM = {
    "BJR": "Brad Jones Racing", "Tim Blanchard Racing": "Brad Jones Racing",
    "DJR": "Dick Johnson Racing", "DJR Team Penske": "Dick Johnson Racing",
    "EM": "Erebus Motorsport", "PE": "Perkins Engineering", "SBR": "Stone Brothers Racing",
    "FPR": "Tickford Racing", "PRA": "Tickford Racing", "Tickford": "Tickford Racing",
    "Ford Performance Racing": "Tickford Racing", "Prodrive Racing Australia": "Tickford Racing",
    "HRT": "Walkinshaw", "Holden Racing Team": "Walkinshaw", "Walkinshaw Racing": "Walkinshaw",
    "Walkinshaw Andretti United": "Walkinshaw", "Walkinshaw TWG Racing": "Walkinshaw",
    "Kelly Racing": "Grove Racing", "Nissan Motorsport": "Grove Racing", "Kelly Grove Racing": "Grove Racing",
    "Charlie Schwerkolt Racing": "Team 18",
    "Tekno Autosports": "PremiAir Racing", "Team Sydney": "PremiAir Racing",
    "Team Sydney by Tekno": "PremiAir Racing",
}


def page_title(year: int) -> str:
    """The championship has changed name twice since 2003."""
    if year <= 2010:
        return f"{year}_V8_Supercar_Championship_Series"
    if year <= 2016:
        return f"{year}_International_V8_Supercars_Championship"
    return f"{year}_Supercars_Championship"


def wiki_page(title: str, name: str) -> str:
    """A Wikipedia page, keeping a local copy so reruns make no requests."""
    cached = CACHE / f"{name}.html"
    if not cached.exists():
        request = Request(f"https://en.wikipedia.org/wiki/{title}", headers={"User-Agent": "racelab/0.1.0"})
        for attempt in range(RETRIES):
            try:
                with urlopen(request, timeout=60) as response:
                    body = response.read()
                break
            except HTTPError as error:
                if error.code != 429 or attempt == RETRIES - 1:
                    raise
                time.sleep(int(error.headers.get("Retry-After") or 20 * (attempt + 1)))
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(body)
        time.sleep(5)
    return cached.read_text(encoding="utf-8")


def season_page(year: int) -> str:
    return wiki_page(page_title(year), str(year))


def clean(text: str) -> str:
    """Cell text without footnote markers, rookie tags or stray spacing."""
    text = re.sub(r"\[[^\]]*\]", "", text)
    text = re.sub(r"\((?:SC|EC|FS|C|R|W)\)", "", text)
    return re.sub(r"\s+", " ", text.replace("\xa0", " ").replace("–", "-")).strip()


def driver_name(text: str) -> str:
    name = " ".join(text.split())
    return SAME_DRIVER.get(name, name)


def operator(team: str) -> str:
    """Who prepared the car. Wikipedia notes this in brackets for single-car entries run by another team."""
    line = team.split("\n")[-1]
    if "\n" in team:  # each name is followed by its rounds
        line = re.sub(r"\s+\d+(?=\s|$)", "", line)
    run_by = re.search(r"\(([^)]*)\)$", line)
    name = run_by[1] if run_by else line
    return SAME_TEAM.get(name, name)


def grid(table) -> list[list[str]]:
    """The table's cells, with merged cells copied into every place they cover."""
    for hidden in table.xpath(".//style|.//script|.//sup"):
        hidden.drop_tree()
    rows, pending = [], {}
    for r, tr in enumerate(table.xpath(".//tr")):
        row, cells = [], iter(tr.xpath("./th|./td"))
        while True:
            c = len(row)
            if (r, c) in pending:
                row.append(pending.pop((r, c)))
                continue
            cell = next(cells, None)
            if cell is None:
                if not any(rr == r and cc > c for rr, cc in pending):
                    break
                row.append("")
                continue
            for br in cell.xpath(".//br"):
                br.tail = "\n" + (br.tail or "")
            text = "\n".join(filter(None, (clean(t) for t in cell.text_content().split("\n"))))
            down = int(re.sub(r"\D", "", cell.get("rowspan", "1")) or 1)
            across = int(re.sub(r"\D", "", cell.get("colspan", "1")) or 1)
            for i in range(across):
                row.append(text)
                for j in range(1, down):
                    pending[(r + j, c + i)] = text
        rows.append(row)
    return rows


def tables(page: str) -> list[list[list[str]]]:
    root = html.document_fromstring(page)
    return [grid(t) for t in root.xpath("//table[contains(@class,'wikitable')]")]


def make_of(manufacturer: str) -> str:
    """Holden and Chevrolet are both General Motors: one replaced the other in 2023."""
    return "GM" if manufacturer in ("Holden", "Chevrolet") else manufacturer


def rounds_of(text: str, total: int) -> set[int]:
    """The rounds in a cell such as "All" or "1-8, 11"."""
    spans = [(int(a), int(b or a)) for a, b in re.findall(r"(\d+)(?:\s*-\s*(\d+))?", text)]
    return {r for a, b in spans for r in range(a, b + 1)} or set(range(1, total + 1))


def results(page: str) -> pd.DataFrame:
    """One row per driver and race: Round, Race, Driver, No, Status and Place (missing if not classified)."""
    table = next(t for t in tables(page) if len(t) > 20 and t[0][0].startswith("Pos") and {"Driver", "No."} <= set(t[0]))
    header = next(r for r in table if r[1] == "Driver" and sum(bool(CIRCUIT.fullmatch(c)) for c in r) > 10)
    columns = [i for i, c in enumerate(header) if CIRCUIT.fullmatch(c)]
    codes = list(dict.fromkeys(header[i] for i in columns))
    rows = []
    for row in table[table.index(header) + 1:]:
        if len(row) <= columns[-1] or row[1] in ("Driver", "") or row == header or not re.search("[a-z]", row[1]):
            continue
        for race, i in enumerate(columns, 1):
            place = re.match(r"\d+", row[i])
            if row[i]:
                rows.append({"Round": codes.index(header[i]) + 1, "Circuit": header[i], "Race": race,
                             "Driver": driver_name(row[1]), "No": row[2], "Place": int(place[0]) if place else None,
                             "Status": row[i]})
    return pd.DataFrame(rows)


def entries(page: str) -> pd.DataFrame:
    """The regular drivers' cars: Make, Team, No, Driver and Rounds. Co-drivers are left out."""
    table = next(t for t in tables(page) if any("Team" in r and "Points" not in r and MAKERS & set(r) for r in t[:3]))
    at = next(i for i, r in enumerate(table) if MAKERS & set(r))
    header = table[at]
    find = lambda *names: next(i for i, c in enumerate(header) if c in names)  # noqa: E731
    columns = {"Make": find(*MAKERS), "Team": find("Team"), "No": find("No."),
               "Driver": find("Driver name", "Drivers", "Driver"), "Rounds": find("Rounds", "Events", "Round")}
    rows = []
    for row in table[at + 1:]:
        if len(row) <= max(columns.values()):
            continue
        entry = {k: row[i] for k, i in columns.items()}
        heading = entry["Make"] == entry["Team"]  # a line across the table, such as "Wildcard entries"
        if re.search("[a-z]", entry["Driver"]) and "N/a" not in entry["Driver"] and not heading:
            rows.append(entry | {"Driver": driver_name(entry["Driver"]), "Make": make_of(entry["Make"])})
    return pd.DataFrame(rows).drop_duplicates()


def season(year: int, retired: bool = False) -> pd.DataFrame:
    """Every classified car in a season's one-driver races, with its make and team.

    With retired, cars that started but were not classified are included, with no Place.

    Races where drivers shared cars are left out, because a place then belongs to two drivers.
    So are the short races for co-drivers alone that set the grid for some of those events.
    """
    page = season_page(year)
    placed = results(page)
    pairs = placed.dropna(subset="Place").groupby("Race")["Place"].agg(lambda p: p.duplicated().sum())
    placed = placed[placed["Race"].isin(pairs.index[pairs < SHARED])]
    placed = placed[placed["Place"].notna() | (retired & placed["Status"].isin(STARTED))]
    cars = entries(page)
    total = int(placed["Round"].max())
    cars["Rounds"] = [rounds_of(r, total) for r in cars["Rounds"]]
    rows = []
    for car in placed.itertuples():
        mine = cars[cars["Driver"] == car.Driver]
        if len(mine) > 1:
            mine = mine[[car.Round in r for r in mine["Rounds"]]]
        options = {(m.Make, operator(m.Team)) for m in mine.itertuples()}
        make, team = options.pop() if len(options) == 1 else (None, None)
        rows.append({"Year": year, "Round": car.Round, "Circuit": car.Circuit, "Race": car.Race,
                     "Driver": car.Driver, "Team": team, "Make": make, "Place": car.Place})
    found = pd.DataFrame(rows)
    guests = found["Team"].isna().groupby(found["Race"]).transform("sum") >= SHARED
    return found[~guests].reset_index(drop=True)


def lap_seconds(text: str) -> float:
    time = re.match(r"(\d+):(\d+\.\d+)", text)
    return 60 * int(time[1]) + float(time[2]) if time else float("nan")


def bathurst_qualifying(page: str) -> dict[str, float]:
    """Each car's qualifying time in seconds, by number, from the session that every car took part in."""
    found = [t for t in tables(page) if t[0][0].startswith("Pos") and "Laps" not in t[0]
             and any(re.search(r"[Tt]ime|Part|Leg", c) for c in t[0])]
    table = max(found, key=len)
    header = table[0]
    at = [i for i, c in enumerate(header) if re.search(r"[Tt]ime|Part|Leg", c)]
    times = {}
    for row in table[1:]:
        laps = [lap_seconds(row[i]) for i in at if i < len(row)]
        times[row[1] if len(row) > 1 else ""] = next((t for t in laps if t == t), float("nan"))
    return times


def bathurst(year: int) -> pd.DataFrame:
    """Every car that started a Bathurst 1000: No, Grid, Qualifying, Place, Laps, Drivers and Team.

    Place is missing if the car was not classified, and Qualifying (in seconds) if it set no time.

    Cars sent to the back or the pit lane have no grid place, so they share the one behind the last car.
    """
    page = wiki_page(f"{year}_Bathurst_1000", f"bathurst-{year}")
    table = next(t for t in tables(page) if len(t) > 15 and {"Laps", "Grid"} <= set(t[0]))
    header = table[0]
    find = lambda *starts: next(i for i, c in enumerate(header) if c.startswith(starts))  # noqa: E731
    pos, laps, grid_at = find("Pos"), find("Laps"), find("Grid")
    drivers, team = find("Driver", "Name"), find("Team", "Entry")
    rows = []
    for row in table[1:]:
        if len(row) <= grid_at or not re.match(r"\d", row[laps]) or row[pos] == "DNS":
            continue
        start = re.match(r"\d+", row[grid_at])
        place, done = re.match(r"\d+", row[pos]), re.match(r"\d+", row[laps])
        rows.append({"Year": year, "Place": int(place[0]) if place else None, "Grid": int(start[0]) if start else None,
                     "Laps": int(done[0]) if done else 0, "No": row[pos + 1], "Status": row[pos], "Drivers": " / ".join(row[drivers].split("\n")),
                     "Team": operator(row[team].split("\n")[0])})
    cars = pd.DataFrame(rows)
    cars["Qualifying"] = cars["No"].map(bathurst_qualifying(page))
    cars["SentBack"] = cars["Grid"].isna()
    cars["Grid"] = cars["Grid"].fillna(cars["Grid"].max() + 1)
    return cars
