"""The two homepages: a circuit with a project at each corner, and a network capture with a project in each row."""

import json
import math
from html import escape
from pathlib import Path

CIRCUIT = "9935"  # Spa-Francorchamps
OUTLINES = Path(__file__).resolve().parents[1] / "docs" / "lap-comparison" / "circuits"
WIDE, EDGE = 1000, 40  # the drawing's width, and the space round it for the numbers
APART = 92  # between two numbers on the drawing, so they stay clear of each other on a phone
REACH = 6  # samples either side of a point when measuring how far it turns


def corners(points: list[tuple[float, float]], count: int) -> list[int]:
    """The sharpest corners of a lap, in the order a car reaches them."""
    n = len(points)

    def turn(i: int) -> float:
        (ax, ay), (bx, by), (cx, cy) = points[i - REACH], points[i], points[(i + REACH) % n]
        change = math.atan2(cy - by, cx - bx) - math.atan2(by - ay, bx - ax)
        return abs((change + math.pi) % (2 * math.pi) - math.pi)

    found: list[int] = []
    for i in sorted(range(n), key=turn, reverse=True):
        if len(found) < count and all(math.dist(points[i], points[j]) > APART for j in found):
            found.append(i)
    if len(found) < count:
        raise ValueError(f"circuit {CIRCUIT} has room for {len(found)} projects, not {count}")
    return sorted(found)


def outline() -> tuple[list[tuple[float, float]], float]:
    """The circuit from measured car positions, turned so its long side lies flat, and the drawing's height."""
    raw = [(x, -y) for x, y, _ in json.loads((OUTLINES / f"{CIRCUIT}.json").read_text(encoding="utf-8"))["points"]]

    def turned(degrees: int) -> list[tuple[float, float]]:
        c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
        return [(x * c - y * s, x * s + y * c) for x, y in raw]

    flat = min((turned(d) for d in range(-90, 90, 2)), key=lambda p: max(y for _, y in p) - min(y for _, y in p))
    left, top = min(x for x, _ in flat), min(y for _, y in flat)
    scale = (WIDE - 2 * EDGE) / (max(x for x, _ in flat) - left)
    placed = [((x - left) * scale + EDGE, (y - top) * scale + EDGE) for x, y in flat]
    return placed, max(y for _, y in placed) + EDGE


def circuit(projects: list[dict], root: str) -> str:
    """The lap: each project's corner, and the stretch of track that leads to it."""
    points, tall = outline()
    places = corners(points, len(projects))

    def path(part: list[tuple[float, float]]) -> str:
        return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in part)

    start = [(x, y) for x, y in points[:2]]
    angle = math.degrees(math.atan2(start[1][1] - start[0][1], start[1][0] - start[0][0]))
    legs = "".join(f'<path class="leg" d="{path(points[a:b + 1])}"/>' for a, b in zip([0, *places], places))
    marks = "".join(
        f'<a href="{root}projects/{p["slug"]}/" tabindex="-1"><circle class="touch" cx="{points[i][0]:.1f}" cy="{points[i][1]:.1f}" r="45"/>'
        f'<circle cx="{points[i][0]:.1f}" cy="{points[i][1]:.1f}" r="17"/><text x="{points[i][0]:.1f}" y="{points[i][1]:.1f}">{n}</text></a>'
        for n, (p, i) in enumerate(zip(projects, places), 1))
    readings = "".join(
        f'<div{"" if n == 0 else " hidden"}><b>{escape(p["row"]["figure"])}</b><p>{escape(p["row"]["measure"])}</p>'
        f'<a href="{root}projects/{p["slug"]}/">{escape(p["title"])}</a></div>' for n, p in enumerate(projects))
    return f"""<div class="lap">
<svg viewBox="0 0 {WIDE} {tall:.0f}" aria-hidden="true"><path class="track" d="{path(points)}Z"/>{legs}
<path class="line" d="M0 -13V13" transform="translate({start[0][0]:.1f} {start[0][1]:.1f}) rotate({angle:.0f})"/>{marks}</svg>
<div class="now">{readings}</div>
</div>"""


def standings(projects: list[dict], root: str) -> str:
    """The same projects as a plain list."""
    seen: set[str] = set()
    rows = []
    for p in projects:
        stage = p["stage"].lower().replace(" ", "-")
        rows.append(f'<li{"" if stage in seen else f' id="{stage}"'}><h3><a href="{root}projects/{p["slug"]}/">{escape(p["title"])}</a></h3></li>')
        seen.add(stage)
    return f'<ol class="standings">{"".join(rows)}</ol>'


def capture(projects: list[dict], root: str, links: list[list[tuple[str, str]]]) -> str:
    """A network capture: a filter, one row for each project, the chosen one's details and its bytes."""
    rows, details = [], []
    for n, (p, tools) in enumerate(zip(projects, links), 1):
        result = p["row"]
        rows.append(f'<li data-about="{escape(" ".join([p["plain"], *p["terms"]]))}"{" class='on'" if n == 1 else ""}><span>{n}</span>'
                    f'<h3><a href="{root}projects/{p["slug"]}/">{escape(p["title"])}</a></h3>'
                    f'<span>{escape(p["kind"])}</span><p>{escape(p["question"])}</p></li>')
        opens = "".join(f'<a class="try" href="{escape(url)}">Open {escape(words[0].lower() + words[1:] if words[1:2].islower() else words)}</a>' for url, words in tools)
        details.append(f"""<article{"" if n == 1 else " hidden"}>
<details open><summary>Result: {escape(result["figure"])}</summary><p>{escape(result["measure"])}</p></details>
<details open><summary>Tested on</summary><p>{escape(result["basis"])}</p></details>
<details><summary>Summary</summary><p>{escape(p["plain"])}</p></details>
<p class="opens"><a href="{root}projects/{p["slug"]}/">Read the project</a>{opens}</p></article>""")
    return f"""<div class="capture">
<div class="filter" role="search" hidden><label for="find" class="unseen">Filter projects</label>
<input id="find" type="search" autocomplete="off" spellcheck="false" placeholder="Filter, such as phishing or logs"></div>
<div class="packets"><p class="heads" aria-hidden="true"><span>No.</span><span>Project</span><span>Type</span><span>Question</span></p>
<ol>{"".join(rows)}</ol><p class="none" role="status" hidden>No project matches.</p></div>
<div class="details">{"".join(details)}</div>
<pre class="bytes" aria-hidden="true"></pre>
<p class="tally"><output id="shown" for="find">Projects: {len(projects)}</output></p>
</div>"""
