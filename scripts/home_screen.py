"""The two homepages: a circuit with a project at each corner, and a network capture with a project in each row."""

import json
import math
from html import escape
from pathlib import Path

CIRCUIT = "11357"  # Monza, 2026: 11 corners, one for each project and one for the next
TURNS = [178, 185, 300, 420, 426, 499, 564, 776, 797, 817, 1028]  # where its official corners 1 to 11 fall among the points below
OUTLINES = Path(__file__).resolve().parents[1] / "docs" / "lap-comparison" / "circuits"
WIDE, EDGE = 1000, 62  # the drawing's width, and the space round it for the numbers
AWAY = 38  # from the track to the middle of a number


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


def beside(points: list[tuple[float, float]], i: int) -> tuple[float, float]:
    """Where a corner's number goes: outside the bend, so the two halves of a chicane get opposite sides."""
    (ax, ay), (x, y), (bx, by) = points[i - 5], points[i], points[i + 5]
    dx, dy = x - (ax + bx) / 2, y - (ay + by) / 2
    long = math.hypot(dx, dy)
    return x + AWAY * dx / long, y + AWAY * dy / long


def entries(projects: list[dict], work: list[dict], root: str) -> list[dict]:
    """What each corner stands for: every finished project, then planned work that has no project yet."""
    listed = [{"title": p["title"], "href": f'{root}projects/{p["slug"]}/', "figure": p["row"]["figure"], "text": p["row"]["measure"],
               "stage": p["stage"].lower().replace(" ", "-"), "next": next((w for w in work if w.get("project") == p["folder"].name), None)}
              for p in projects]
    listed += [{"title": w["title"], "href": "#working-on", "figure": w["stage"], "text": w["about"], "new": True}
               for w in work if "project" not in w]
    if len(listed) != len(TURNS):
        raise ValueError(f"home_screen.py: the circuit has {len(TURNS)} corners for {len(listed)} projects, so choose another in CIRCUIT and TURNS")
    return listed


def circuit(listed: list[dict]) -> str:
    """The lap: a number at each corner, and the stretch of track that leads to it."""
    points, tall = outline()

    def path(part: list[tuple[float, float]]) -> str:
        return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in part)

    (sx, sy), (ex, ey) = points[:2]
    angle = math.degrees(math.atan2(ey - sy, ex - sx))
    legs = "".join(f'<path class="leg" d="{path(points[a:b + 1])}"/>' for a, b in zip([0, *TURNS], TURNS))
    marks, readings = [], []
    for n, (e, i) in enumerate(zip(listed, TURNS), 1):
        x, y = beside(points, i)
        at = f'cx="{x:.1f}" cy="{y:.1f}"'
        marks.append(f'<a href="{e["href"]}" tabindex="-1"{' class="new"' if "new" in e else ""}><circle class="touch" {at} r="30"/><circle {at} r="17"/>'
                     f'<text x="{x:.1f}" y="{y:.1f}">{n}</text></a>')
        working = f'<p>In progress: {escape(e["next"]["title"])}</p>' if e.get("next") else ""
        readings.append(f'<div{"" if n == 1 else " hidden"}><b>{escape(e["figure"])}</b><p>{escape(e["text"])}</p>{working}'
                        f'<a href="{e["href"]}">{escape(e["title"])}</a></div>')
    return f"""<div class="lap">
<svg viewBox="0 0 {WIDE} {tall:.0f}" aria-hidden="true"><path class="track" d="{path(points)}Z"/>{legs}
<path class="line" d="M0 -13V13" transform="translate({sx:.1f} {sy:.1f}) rotate({angle:.0f})"/>{"".join(marks)}</svg>
<div class="now">{"".join(readings)}</div>
</div>"""


def standings(listed: list[dict]) -> str:
    """The same projects as a plain list, and what is planned or in progress."""
    seen: set[str] = set()
    rows = []
    for e in listed:
        stage = e.get("stage", "")
        working = e["figure"] if "new" in e else "In progress" if e["next"] else ""
        heading = "h3" if "new" not in e else "p"
        rows.append(f'<li{f' id="{stage}"' if stage and stage not in seen else ""}><{heading}><a href="{e["href"]}">{escape(e["title"])}</a></{heading}>'
                    f'{f"<small>{escape(working)}</small>" if working else ""}</li>')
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
