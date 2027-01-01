"""The two homepages: a circuit with a project at each corner, and a network capture with a project in each row."""

import json
import math
from html import escape
from pathlib import Path

TRACK = Path(__file__).parent / "templates" / "interlagos.json"  # measured by home_circuit.mjs, in metres with north up
EDGE, AWAY = 72, 47  # metres of space round the drawing, and from the track to the middle of a number
CORNERS = 15
NEAR = 24  # how much of the centre line lights up on each side of a corner, in points
INNER = {2, 7, 8}  # corners numbered inside the bend, where the pit lane or another part of the track is outside


def path(points: list[list[float]]) -> str:
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points)


def beside(points: list[list[float]], i: int, away: float) -> tuple[float, float]:
    """Where a corner's number goes: outside the bend, so the two halves of a chicane get opposite sides."""
    (ax, ay), (x, y), (bx, by) = points[i - 8], points[i], points[(i + 8) % len(points)]
    dx, dy = x - (ax + bx) / 2, y - (ay + by) / 2
    long = math.hypot(dx, dy)
    return x + away * dx / long, y + away * dy / long


def entries(projects: list[dict], work: list[dict], root: str) -> list[dict]:
    """What each corner stands for: every finished project, then as much of the work under way as there are corners left for."""
    listed = [{"title": p["title"], "href": f'{root}projects/{p["slug"]}/', "card": p["card"],
               "stage": p["stage"].lower().replace(" ", "-")}
              for p in projects]
    listed += [{"title": w["title"], "href": f"#work-{n}", "card": w["about"], "new": "Coming soon" if w.get("soon") else w["stage"]}
               for n, w in enumerate(work, 1)]
    return listed[:max(len(projects), CORNERS)]  # the rest is still in the Working on section


def circuit(listed: list[dict]) -> str:
    """Interlagos with a number at each corner, and the pole lap for site.js to drive round it."""
    track = json.loads(TRACK.read_text(encoding="utf-8"))
    turns, middle = track["turns"], track["middle"]
    if len(listed) > len(turns):
        raise ValueError(f"home_screen.py: {len(listed)} projects do not fit on {len(turns)} corners")
    left, top = min(x for x, _ in middle) - EDGE, max(y for _, y in middle) + EDGE
    wide, tall = max(x for x, _ in middle) + EDGE - left, top - min(y for _, y in middle) + EDGE

    def flip(points: list[list[float]]) -> list[list[float]]:
        return [[x - left, top - y] for x, y, *_ in points]

    middle, corners = flip(middle), [turn["at"] for turn in turns]
    band = f'{path(flip(track["left"]))}Z{path(flip(track["right"]))}Z'
    legs = []
    for before, at, after in zip([0, *corners], corners[:len(listed)], corners[1:]):  # the track around each corner
        a, b = max(at - NEAR, (before + at) // 2), min(at + NEAR, (at + after) // 2)
        legs.append(f'<path class="leg" d="{path(middle[a:b + 1])}"/>')
    marks, readings = [], []
    for n, turn in enumerate(turns, 1):
        x, y = beside(middle, turn["at"], -AWAY if n in INNER else AWAY)
        words = f'<text x="{x:.1f}" y="{y:.1f}">{n}</text>'
        if n > len(listed):
            marks.append(f'<g class="open">{words}</g>')
            continue
        e = listed[n - 1]
        marks.append(f'<a href="{e["href"]}" tabindex="-1"><rect class="touch" x="{x - 36:.1f}" y="{y - 36:.1f}" width="72" height="72"/><rect x="{x - 21:.1f}" y="{y - 21:.1f}" width="42" height="42"/>{words}</a>')
        readings.append(f'<div{"" if n == 1 else " hidden"}><small>Turn {n}, {escape(turn["name"])}{f". {e["new"]}" if "new" in e else ""}</small>'
                        f'<b><a href="{e["href"]}">{escape(e["title"])}</a></b><p>{escape(e["card"])}</p></div>')
    passed = [round(min(range(len(track["lap"])), key=lambda i: math.dist(track["lap"][i][:2], track["middle"][at])) * track["every"], 1)
              for at in corners]  # when the car reaches each corner, in seconds
    data = {"every": track["every"], "time": track["time"], "turns": passed,
            "lap": [[round(x - left, 1), round(top - y, 1)] for x, y, *_ in track["lap"]]}
    return f"""<div class="at-corner">{"".join(readings)}</div>
<figure class="lap"><svg viewBox="0 0 {wide:.0f} {tall:.0f}" aria-hidden="true">
<path class="track" pathLength="1" fill-rule="evenodd" d="{band}"/>{"".join(legs)}
{"".join(marks)}<circle id="car" cx="{data["lap"][0][0]}" cy="{data["lap"][0][1]}" r="15"/></svg>
<figcaption>{escape(track["driver"])}, {escape(track["session"])}</figcaption>
<script type="application/json" id="lap-data">{json.dumps(data, separators=(",", ":"), ensure_ascii=False)}</script></figure>"""


def standings(listed: list[dict]) -> str:
    """The same projects as a plain list, each with what it is. They stand in two stacks of the same height."""
    left = (len(listed) + 1) // 2
    right = len(listed) - left
    seen: set[str] = set()
    rows = []
    for e in listed:
        stage, tag = e.get("stage", ""), "p" if "new" in e else "h3"
        n = len(rows)
        # Both stacks share one fine grid, so a stack with fewer slabs has taller ones.
        place = f"--row:{n * right + 2}/span {right}" if n < left else f"--row:{(n - left) * left + 2}/span {left};--side:3;--way:-1"
        rows.append(f'<li value="{n + 1}" style="{place}"{f' id="{stage}"' if stage and stage not in seen else ""}><{tag}><a href="{e["href"]}">{escape(e["title"])}</a></{tag}>'
                    f'<p class="card">{escape(e["card"])}</p></li>')
        seen.add(stage)
    return f'<h2 class="unseen">Projects</h2><ol class="standings" role="list">{"".join(rows)}</ol>'


def capture(projects: list[dict], root: str, links: list[list[tuple[str, str]]]) -> str:
    """A network capture: a filter, one row for each project, and the chosen one's details."""
    rows, details = [], []
    for n, (p, tools) in enumerate(zip(projects, links), 1):
        rows.append(f'<li data-about="{escape(" ".join([p["plain"], *p["terms"]]))}"{" class='on'" if n == 1 else ""}>'
                    f'<h3><a href="{root}projects/{p["slug"]}/">{escape(p["title"])}</a></h3>'
                    f'<span>{escape(p["kind"])}</span><p>{escape(p["card"])}</p></li>')
        opens = "".join(f'<a class="try" href="{escape(url)}">Open {escape(words[0].lower() + words[1:] if words[1:2].islower() else words)}</a>' for url, words in tools)
        details.append(f"""<article{"" if n == 1 else " hidden"}>
<p class="asks">{escape(p["question"])}</p>
<p>{escape(p["plain"])}</p>
<p class="opens"><a href="{root}projects/{p["slug"]}/">Read the project</a>{opens}</p></article>""")
    return f"""<h2 class="unseen">Projects</h2>
<div class="capture">
<div class="filter" role="search" hidden><label for="find" class="unseen">Filter projects</label>
<input id="find" type="search" autocomplete="off" spellcheck="false" placeholder="Filter, such as phishing or logs"></div>
<div class="packets"><p class="heads" aria-hidden="true"><span>Project</span><span>Type</span><span>Summary</span></p>
<ol>{"".join(rows)}</ol><p class="none" role="status" hidden>No project matches.</p></div>
<div class="details">{"".join(details)}</div>
<p class="tally"><output id="shown" for="find">Projects: {len(projects)}</output> <button type="button" id="tour" hidden>Pause</button></p>
</div>"""


def rack(count: int) -> str:
    """A rack seen from a corner, with a slab for each project. The chosen one slides out as the list below goes through them."""
    wide, deep, thick, gap = 190, 120, 15, 4
    across, back = (.866, .5), (.866, -.5)  # where one unit along each edge goes on the screen

    def at(a: float, b: float, up: float) -> str:
        return f"{a * across[0] + b * back[0]:.1f} {a * across[1] + b * back[1] - up:.1f}"

    slabs = []
    for n in reversed(range(count)):  # drawn from the bottom up, so that each covers the one under it
        low = (count - 1 - n) * (thick + gap)
        high = low + thick
        faces = (("top", [(0, 0, high), (wide, 0, high), (wide, deep, high), (0, deep, high)]),
                 ("front", [(0, 0, low), (wide, 0, low), (wide, 0, high), (0, 0, high)]),
                 ("end", [(wide, 0, low), (wide, deep, low), (wide, deep, high), (wide, 0, high)]))
        slabs.append(f'<g class="slab" data-row="{n}">'
                     + "".join(f'<path class="{face}" d="M{"L".join(at(*corner) for corner in corners)}Z"/>' for face, corners in faces) + "</g>")
    top, left = -(deep / 2 + count * (thick + gap)), -60
    width, height = (wide + deep) * .866 + 60 + 8, wide / 2 + 40 - top
    return f'<svg class="rack" viewBox="{left} {top - 4:.0f} {width:.0f} {height:.0f}" aria-hidden="true">{"".join(slabs)}</svg>'
