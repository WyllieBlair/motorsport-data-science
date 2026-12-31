"""The live result at the top of each homepage: two laps on one side, detection rates on the other."""

import json
from html import escape
from pathlib import Path

TEMPLATES = Path(__file__).parent / "templates"
WIDE, TALL = 1000, 100  # the drawing is stretched to fit, so labels are placed over it in HTML


def lap_time(seconds: float) -> str:
    whole = round(seconds * 1000)
    return f"{whole // 60000}:{whole % 60000 / 1000:06.3f}"


def signed(value: float, digits: int = 3) -> str:
    return f"{'−' if value < 0 else '+'}{abs(value):.{digits}f}"


def two_laps(root: str) -> str:
    """Two qualifying laps from scripts/home_lap.mjs. The page shows them without JavaScript; site.js adds the cursor."""
    lap = json.loads((TEMPLATES / "home-lap.json").read_text(encoding="utf-8"))
    fast, slow, far, delta = lap["fast"], lap["slow"], lap["km"][-1], lap["delta"]
    low, high = -0.2, 0.4  # seconds either side of level

    def path(values: list[float], bottom: float, top: float) -> str:
        return "M" + "L".join(f"{WIDE * km / far:.0f} {TALL * (top - v) / (top - bottom):.1f}" for km, v in zip(lap["km"], values))

    def area(values: list[float]) -> str:
        level = TALL * high / (high - low)
        return f"{path(values, low, high)}L{WIDE} {level:.1f}L0 {level:.1f}Z"

    def cells(mine: dict, other: dict) -> str:
        return "".join(f'<td{" class='fastest'" if a < b else ""}>{a:.3f}</td>' for a, b in zip(mine["sectors"], other["sectors"]))

    def lines(ticks: list[tuple[float, str]], bottom: float, top: float) -> tuple[str, str]:
        at = [(100 * (top - v) / (top - bottom), v, text) for v, text in ticks]
        return ("".join(f'<line{" class='base'" if v == 0 and bottom < 0 else ""} x1="0" x2="{WIDE}" y1="{y:.1f}" y2="{y:.1f}"/>' for y, v, _ in at),
                "".join(f'<span style="left:0;top:calc({y:.1f}% - 8px)">{text}</span>' for y, _, text in at))

    speed_grid, speed_names = lines([(100, "100"), (200, "200"), (300, "300")], 0, 360)
    delta_grid, delta_names = lines([(0.2, "+0.2"), (0, "0")], low, high)
    corners = "".join(f'<span class="at" style="left:{100 * c["km"] / far:.1f}%;bottom:4px">C{c["number"]}</span>' for c in lap["corners"])
    top = lap["corners"][0]
    data = json.dumps({"km": lap["km"], "fast": fast["speed"], "slow": slow["speed"], "delta": delta}, separators=(",", ":"))
    return f"""<section class="screen" aria-labelledby="screen-title">
<header><h2 id="screen-title">{escape(lap["session"])}, {lap["part"]}: {fast["name"]} and {slow["name"]}</h2>
<a href="{root}{lap["link"]}">Open in lap comparison</a></header>
<table><thead><tr><th>Driver</th><th>S1</th><th>S2</th><th>S3</th><th>Lap</th><th>Gap</th></tr></thead>
<tbody><tr><td><i class="trace-swatch"></i>{fast["name"]}</td>{cells(fast, slow)}<td>{lap_time(fast["time"])}</td><td></td></tr>
<tr><td><i class="trace-swatch second"></i>{slow["name"]}</td>{cells(slow, fast)}<td>{lap_time(slow["time"])}</td><td>{signed(slow["time"] - fast["time"])}</td></tr></tbody></table>
<div class="plots" id="plots" data-start="{top["km"]}">
<h3>Speed, km/h <output id="plot-speed"></output></h3>
<div class="field"><svg viewBox="0 0 {WIDE} {TALL}" preserveAspectRatio="none" role="img" aria-label="Speed of both laps against distance. {slow["name"]} lost most at corner {top["number"]}, {top["lost"]:.2f} seconds.">{speed_grid}<path d="{path(fast["speed"], 0, 360)}"/><path class="second" d="{path(slow["speed"], 0, 360)}"/></svg>{speed_names}{corners}</div>
<h3>{slow["name"]} time lost, s <output id="plot-delta"></output></h3>
<div class="field low"><svg viewBox="0 0 {WIDE} {TALL}" preserveAspectRatio="none" aria-hidden="true">{delta_grid}<path class="lost" d="{area([max(v, 0) for v in delta])}"/><path class="won" d="{area([min(v, 0) for v in delta])}"/><path d="{path(delta, low, high)}"/></svg>{delta_names}</div>
<p class="along"><span>0 km</span><span id="plot-at"></span><span>{far:.1f} km</span></p>
</div>
<p class="note-line"><span class="fastest">Purple</span>: quicker of the two in that sector. C marks the three corners where {slow["name"]} lost most.</p>
<script type="application/json" id="plot-data">{data}</script>
</section>"""


def detections(root: str) -> str:
    """How much each detector caught, against the usual way of doing the same job."""
    rows = json.loads((TEMPLATES / "home-detections.json").read_text(encoding="utf-8"))
    items = "\n".join(
        f'<li><p><a href="{root}projects/{r["project"].split("-", 1)[1]}/">{escape(r["what"])}</a><b>{escape(r["shown"])}</b></p>'
        f'<div class="gauge" aria-hidden="true"><i style="width:{100 * r["model"]:.0f}%"></i><u style="left:{100 * r["usual"]:.0f}%"></u></div>'
        f'<small>{escape(r["against"])}. {escape(r["basis"])}.</small></li>' for r in rows)
    return f"""<section class="screen" aria-labelledby="screen-title">
<header><h2 id="screen-title">Models against the usual method</h2></header>
<ol class="rates">
{items}
</ol>
<p class="note-line"><i class="trace-swatch"></i>Model <i class="trace-swatch second" style="margin-left:16px"></i>Usual method. Scale 0 to 100%.</p>
</section>"""
