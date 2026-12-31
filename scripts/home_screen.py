"""The two homepages: a circuit with a project at each corner, and a network capture with a project in each row."""

import json
import math
from html import escape
from pathlib import Path

TRACK = Path(__file__).parent / "templates" / "interlagos.json"  # measured by home_circuit.mjs, in metres with north up
EDGE, AWAY = 70, 44  # metres of space round the drawing, and from the track to the middle of a number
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
    """What each corner stands for: every finished project, then the work under way."""
    listed = [{"title": p["title"], "href": f'{root}projects/{p["slug"]}/', "figure": p["row"]["figure"], "text": p["row"]["measure"],
               "stage": p["stage"].lower().replace(" ", "-")}
              for p in projects]
    listed += [{"title": w["title"], "href": f"#work-{n}", "figure": w["stage"], "text": w["about"], "new": True}
               for n, w in enumerate(work, 1)]
    return listed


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
        e, at = listed[n - 1], f'cx="{x:.1f}" cy="{y:.1f}"'
        marks.append(f'<a href="{e["href"]}" tabindex="-1"{' class="new"' if "new" in e else ""}><circle class="touch" {at} r="36"/><circle {at} r="22"/>{words}</a>')
        readings.append(f'<div{"" if n == 1 else " hidden"}><small>Turn {n}, {escape(turn["name"])}</small><b>{escape(e["figure"])}</b><p>{escape(e["text"])}</p>'
                        f'<a href="{e["href"]}">{escape(e["title"])}</a></div>')
    start = track["line"]
    (ax, ay), (bx, by) = middle[int(start)], middle[int(start) + 1]
    turned = math.degrees(math.atan2(by - ay, bx - ax))
    whole = round(track["time"] * 1000)
    passed = [round(min(range(len(track["lap"])), key=lambda i: math.dist(track["lap"][i][:2], track["middle"][at])) * track["every"], 1)
              for at in corners]  # when the car reaches each corner, in seconds
    data = {"every": track["every"], "time": track["time"], "turns": passed,
            "lap": [[round(x - left, 1), round(top - y, 1), speed, brake] for x, y, speed, brake in track["lap"]]}
    return f"""<div class="now">{"".join(readings)}</div>
<figure class="lap"><svg viewBox="0 0 {wide:.0f} {tall:.0f}" aria-hidden="true">
<path class="pit" d="{path(flip(track["pit"]))}"/><path class="track" fill-rule="evenodd" d="{band}"/>{"".join(legs)}
<path class="line" d="M0 -12V12" transform="translate({ax:.1f} {ay:.1f}) rotate({turned:.0f})"/><g id="driven"></g><circle id="car" r="13" cx="{data["lap"][0][0]}" cy="{data["lap"][0][1]}"/>{"".join(marks)}
<g id="live" transform="translate({wide * 0.52:.0f} {tall * 0.72:.0f})"><text id="speed"></text><text id="clock" y="66"></text></g></svg>
<figcaption><span>Interlagos. {escape(track["driver"])}, {escape(track["session"])}, {whole // 60000}:{whole % 60000 / 1000:06.3f}</span>
<span id="red" hidden>Red shows braking</span><button type="button" id="drive" hidden>Pause</button></figcaption>
<script type="application/json" id="lap-data">{json.dumps(data, separators=(",", ":"), ensure_ascii=False)}</script></figure>"""


def standings(listed: list[dict]) -> str:
    """The same projects as a plain list, with the stage of any work under way."""
    seen: set[str] = set()
    rows = []
    for e in listed:
        stage, tag = e.get("stage", ""), "p" if "new" in e else "h3"
        rows.append(f'<li{f' id="{stage}"' if stage and stage not in seen else ""}><{tag}><a href="{e["href"]}">{escape(e["title"])}</a></{tag}>'
                    f'{f"<small>{escape(e["figure"])}</small>" if "new" in e else ""}</li>')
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
