"""Build the site in docs/ from the project folders.

Each projects/NN-slug/ folder needs a project.json (its card) and a README.md
(its page, served at projects/slug/). See the main README for the fields.
"""

import hashlib
import json
import math
import re
import struct
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
TEMPLATES = ROOT / "scripts" / "templates"
REPO = "https://github.com/WyllieBlair/motorsport-data-science"
SITE_URL = "https://wyllieblair.github.io/motorsport-data-science/"
STATUSES = ["First results", "In progress", "Planned"]
HERO_WIDTH = 1200
SPEED_COLOURS = [(74, 44, 155), (139, 112, 214), (226, 188, 214), (237, 32, 36)]  # slow to fast
WORK_STAGES = ["Idea", "Planned", "Building", "Testing", "Finished"]  # for the Working on sections
ALWAYS_OPEN = {"Why it matters", "Results", "Method", "How it works", "Limits"}  # sections of a project page
LAST = {"How I built it", "Problems I ran into", "Next steps", "Reproduce it"}
ACTIVE_TAGS = {"script", "style", "iframe", "object", "embed", "form", "base", "meta", "link", "svg", "math"}
REQUIRED = {"title", "order", "question", "status"}
SIDES = ("motorsport", "security")
HOMES = {"motorsport": "", "security": "security/"}
LISTS = {"motorsport": "projects/", "security": "security/#projects"}  # where each side lists its projects
STAGES = {  # the homepage and menu follow a race weekend
    "Setting up the car": "What makes a lap fast, and what a driver or a sensor is getting wrong.",
    "Qualifying": "Where drivers find time, and where they lose it.",
    "The race": "When to stop, and what could change the plan.",
    "After the flag": "What the results say about the cars and the drivers.",
}


def fill(template: str, **values: str) -> str:
    text = (TEMPLATES / template).read_text(encoding="utf-8")
    return re.sub(r"\{\{(\w+)\}\}", lambda match: values[match[1]], text)


def load_glossary() -> dict[str, str]:
    return json.loads((TEMPLATES / "glossary.json").read_text(encoding="utf-8"))


def load_projects(side: str = "motorsport") -> list[dict]:
    """Every project shown on one side of the site: results first, then in the order that side lists them."""
    glossary = load_glossary()
    projects = []
    for path in sorted((ROOT / "projects").glob("*/project.json")):
        project = json.loads(path.read_text(encoding="utf-8"))
        name = path.relative_to(ROOT)
        if project.setdefault("side", "motorsport") not in SIDES:
            raise ValueError(f"{name}: side must be one of {', '.join(SIDES)}")
        if project.get("archived") or project["side"] != side:  # archived ones are kept in the repository only
            continue
        if missing := REQUIRED - project.keys():
            raise ValueError(f"{name} is missing {', '.join(sorted(missing))}")
        if project["status"] not in STATUSES:
            raise ValueError(f"{name}: status must be one of {', '.join(STATUSES)}")
        if side == "motorsport" and project.get("stage") not in STAGES:
            raise ValueError(f"{name}: stage must be one of {', '.join(STAGES)}")
        if project["status"] == "First results" and not {"finding", "row", "plain"} <= project.keys():
            raise ValueError(f"{name} has results, so it needs a finding, a row and a plain summary")
        if "image" in project and "alt" not in project:
            raise ValueError(f"{name}: the image needs alt text")
        if unknown := set(project.get("terms", [])) - glossary.keys():
            raise ValueError(f"{name}: add {', '.join(sorted(unknown))} to glossary.json")
        project["folder"] = path.parent
        project["slug"] = path.parent.name.split("-", 1)[1]
        projects.append(project)
    stages = list(STAGES)
    return sorted(projects, key=lambda p: (
        STATUSES.index(p["status"]), stages.index(p["stage"]) if side == "motorsport" else 0, p["order"], p["folder"]))


def site_link(target: str, folder: Path) -> str:
    """Point a relative README link at the matching page, or at the file on GitHub."""
    if re.match(r"[a-z]+:|#", target):
        return target
    path, hash_, anchor = target.partition("#")
    full = (folder / path).resolve()
    if not full.exists():
        raise FileNotFoundError(f"{folder.name}/README.md links to {target}, which does not exist")
    local = full.relative_to(ROOT)
    if local.parts[0] == "docs":
        url = "../../" + local.relative_to("docs").as_posix() + ("/" if full.is_dir() else "")
        return url.removesuffix("index.html") + hash_ + anchor
    home = full.parent if full.name == "README.md" else full
    card = home / "project.json"
    if card.exists() and not json.loads(card.read_text(encoding="utf-8")).get("archived"):
        return f"../{home.name.split('-', 1)[1]}/{hash_}{anchor}"
    kind = "tree" if full.is_dir() else "blob"
    return f"{REPO}/{kind}/main/{local.as_posix()}{hash_}{anchor}"


def image_link(match: re.Match) -> str:
    """A chart that opens full size, with its shape given so the page does not jump as it loads."""
    name = DOCS / "assets" / Path(match[1]).name
    size = ""
    if name.suffix == ".png" and name.exists():
        width, height = struct.unpack(">II", name.read_bytes()[16:24])
        size = f' width="{width}" height="{height}"'
    image = f'{match[0].rstrip("/> ")}{size}>'
    if (DOCS / "assets" / "phone" / name.name).exists():  # drawn again for a narrow screen
        phone = match[1].replace("assets/", "assets/phone/")
        return (f'<a class="zoom redrawn" href="{match[1]}"><picture><source media="(max-width:640px)" srcset="{phone}">'
                f'{image}</picture></a>')
    return f'<a class="zoom" href="{match[1]}">{image}</a>'


class SafetyCheck(HTMLParser):
    """Stops the build if a README would put running code, or a picture from another site, on a page."""

    def __init__(self, name: str):
        super().__init__()
        self.name = name

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ACTIVE_TAGS:
            raise ValueError(f"{self.name} may not use <{tag}>")
        for key, value in attrs:
            address = re.sub(r"[\s\x00-\x1f]", "", value or "").lower()  # browsers ignore these inside an address
            scheme = re.match(r"[^/?#]*?:|//", address)
            if key.startswith("on") or key in ("style", "srcset", "srcdoc", "formaction"):
                raise ValueError(f"{self.name} may not use {key} on <{tag}>")
            if scheme and (key == "src" or key == "href" and scheme[0] not in ("https:", "http:", "mailto:")):
                raise ValueError(f"{self.name} may not use the address {value} in {key}")


def render_readme(folder: Path) -> tuple[str, list[dict]]:
    """The README as HTML without its title and question, plus its sections."""
    text = (folder / "README.md").read_text(encoding="utf-8")
    text = re.sub(r"\A# .+\n+(\*\*Question:\*\*.+\n+)?", "", text)
    converter = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists", "toc"])
    html = converter.convert(text)
    check = SafetyCheck(f"{folder.name}/README.md")
    check.feed(html)
    check.close()
    html = re.sub(
        r'(<(?:a|img)\b[^>]*?\b(?:href|src)=")([^"]+)"',
        lambda match: f'{match[1]}{site_link(match[2], folder)}"', html,
    )
    html = re.sub(r'<img [^>]*?src="([^"]+)"[^>]*>', image_link, html)
    html = html.replace("<pre>", '<pre tabindex="0">')  # long commands scroll sideways
    html = html.replace("<table>", '<div class="scroll" tabindex="0"><table>')
    html = html.replace("</table>", "</table></div>")
    html = re.sub(  # long cells wrap, short ones such as "0.04 to 0.08" stay whole
        r"<td>(.*?)</td>",
        lambda cell: f'<td class="long">{cell[1]}</td>' if len(re.sub("<.+?>", "", cell[1])) > 34 else cell[0], html,
    )
    return html, converter.toc_tokens


def fold(html: str) -> str:
    """Leave the sections most people want open, and fold the rest under their headings."""
    start, *parts = re.split(r"(?=<h2 )", html)
    names = [unescape(re.sub("<.+?>", "", part.partition("</h2>")[0])) for part in parts]
    first = next((i for i, name in enumerate(names) if name not in ALWAYS_OPEN), -1)  # what was found
    if "Results" in names or names[first] in LAST:
        first = -1
    for i, (name, part) in enumerate(zip(names, parts)):
        if name not in ALWAYS_OPEN and i != first:
            heading, _, rest = part.partition("</h2>")
            parts[i] = f'<details class="part"><summary>{heading}</h2></summary>{rest}</details>\n'
    return start + "".join(parts)


def pill(project: dict) -> str:
    """A label for a project that can be tried, or that has no results yet."""
    label = "Interactive" if "demo" in project else project["status"]
    if label == "First results":
        return ""
    return f'<span class="pill {label.lower().replace(" ", "-")}">{label}</span>'


def terms(words: list[str]) -> str:
    """The words a newcomer may not know, folded away."""
    if not words:
        return ""
    glossary = load_glossary()
    entries = "".join(f"<div><dt>{escape(t)}</dt><dd>{escape(glossary[t])}</dd></div>" for t in words)
    return f'<details class="terms"><summary>Key terms explained</summary><dl>{entries}</dl></details>'


def load_tools() -> dict[str, dict]:
    return json.loads((TEMPLATES / "tools.json").read_text(encoding="utf-8"))


# Icons beside a project: one to try, or one to read.
PLAY = '<path d="M5 3l15 9-15 9Z"/>'
PAGE = '<path d="M5 2h10l5 5v15H5ZM9 11h7M9 16h7"/>'


def tool_links(project: dict, root: str) -> list[tuple[str, str]]:
    """Every interactive page of a project, its main one first: the address and the words for the link."""
    links = [(root + project["demo"], "Try it")] if "demo" in project else []
    return links + [(f"{root}{tool}/", about_tool["name"]) for tool, about_tool in load_tools().items()
                    if about_tool["project"] == project["slug"] and "name" in about_tool]


def row(project: dict, root: str = "") -> str:
    """One project in a list: its name, its question and, where there is room, its key number."""
    result = project.get("row", {})
    links = "".join(f'<a class="try" href="{escape(url)}">{escape(words)}</a>' for url, words in tool_links(project, root))
    evidence = (f'<p class="figure"><b>{escape(result["figure"])}</b> {escape(result["measure"])}</p>'
                f'<p class="basis">{escape(result["basis"])}</p>') if result else pill(project)
    icon = PLAY if links else PAGE
    return (f'<li data-about="{escape(" ".join([project.get("plain", ""), *project.get("terms", [])]))}"><svg viewBox="0 0 24 24" aria-hidden="true">{icon}</svg>'
            f'<div><h3><a href="{root}projects/{project["slug"]}/">{escape(project["title"])}</a></h3>'
            f'<p>{escape(project["question"])}</p>{links}</div>{evidence}</li>')


def stage_id(stage: str) -> str:
    return stage.lower().replace(" ", "-")


def stage_links(projects: list[dict]) -> str:
    """A link to each part of the race weekend, with how many projects it has."""
    counts = {s: sum(p["stage"] == s for p in projects) for s in STAGES}
    return "\n".join(f'<li><a href="#{stage_id(s)}">{s} <span>{n}</span></a></li>' for s, n in counts.items() if n)


def boards(projects: list[dict]) -> str:
    """The homepage's way in: each part of the race weekend, what it covers and its strongest project."""
    rows = []
    for stage, intro in STAGES.items():
        if inside := [p for p in projects if p["stage"] == stage]:
            first = inside[0]
            rows.append(f'<li><p class="count"><span>{len(inside)}</span></p><div><h3><a href="projects/#{stage_id(stage)}">{stage}</a></h3><p>{intro}</p></div>'
                        f'<p class="first">First up: '
                        f'<a href="projects/{first["slug"]}/">{escape(first["title"])}</a></p></li>')
    return "\n".join(rows)


def stages(projects: list[dict]) -> str:
    groups = []
    for stage, intro in STAGES.items():
        rows = "\n".join(row(p, "../") for p in projects if p["stage"] == stage)
        if rows:
            groups.append(f'<section class="board slab" id="{stage_id(stage)}"><header><h2>{stage}</h2><span>{intro}</span></header>\n'
                          f'<div class="rows"><ol>{rows}</ol></div></section>')
    return "\n".join(groups)


def working_on(side: str, root: str, folder: Path = TEMPLATES) -> str:
    """Work under way on one side of the portfolio: the stage each piece has reached and its end goal."""
    rows = []
    for work in json.loads((folder / "working-on.json").read_text(encoding="utf-8"))[side]:
        if work["stage"] not in WORK_STAGES:
            raise ValueError(f"working-on.json: stage must be one of {', '.join(WORK_STAGES)}")
        reached = WORK_STAGES.index(work["stage"]) + 1
        steps = '<i class="on"></i>' * reached + "<i></i>" * (len(WORK_STAGES) - reached)
        link = ""
        if "project" in work:
            project = json.loads((ROOT / "projects" / work["project"] / "project.json").read_text(encoding="utf-8"))
            link = (f'<a href="{root}projects/{work["project"].split("-", 1)[1]}/">'
                    f'Builds on: {escape(project["title"])}</a>')
        rows.append(f"""<details><summary><h3>{escape(work["title"])}</h3>
<span class="reached"><b>{work["stage"]}</b> Stage {reached} of {len(WORK_STAGES)}</span>
<span class="steps" aria-hidden="true">{steps}</span></summary>
<p>{escape(work["about"])}</p>
<h4>Now</h4><p>{escape(work["now"])}</p>
<h4>End goal</h4><p>{escape(work["goal"])}</p>{link}</details>""")
    return fill("working-on.html", rows="\n".join(rows))


# Icons on the button that switches between the two sides of the portfolio.
PADLOCK = '<path d="M5 7V5a5 4 0 0 1 10 0v2M3 8.2h14v6.6H3Z"/>'
FLAG = '<path d="M3 16V1h14v9H3M10 1v9M3 5.5h14"/>'


def wall_colour(speed: float, side_on: float) -> str:
    """Colour for a speed from 0 (slowest) to 1, darker where the wall turns away."""
    place = speed * (len(SPEED_COLOURS) - 1)
    i = min(int(place), len(SPEED_COLOURS) - 2)
    light = 0.7 + 0.3 * side_on
    return "#" + "".join(f"{round((a + (b - a) * (place - i)) * light):02x}"
                         for a, b in zip(SPEED_COLOURS[i], SPEED_COLOURS[i + 1]))


def hero_lap() -> dict[str, str]:
    """The homepage drawing: a real lap, with a wall as tall as the car is fast.

    The circuit lies on the ground, seen at an angle from the side. Each piece
    of wall covers an equal slice of time, and the furthest are drawn first.
    """
    lap = json.loads((TEMPLATES / "hero-lap.json").read_text(encoding="utf-8"))
    margin, tilt, height = 40, 0.42, 0.34
    scale = (HERO_WIDTH - 2 * margin) / (max(lap["x"]) - min(lap["x"]))
    ground = [((x - min(lap["x"])) * scale + margin, (max(lap["y"]) - y) * scale * tilt)
              for x, y in zip(lap["x"], lap["y"])]
    top = min(y - v * height for (_, y), v in zip(ground, lap["speed"])) - 16
    ground = [(round(x, 1), round(y - top, 1)) for x, y in ground]
    walls = [(x, round(y - v * height, 1)) for (x, y), v in zip(ground, lap["speed"])]

    slowest, fastest = min(lap["speed"]), max(lap["speed"])
    pieces = []
    for i in range(len(ground) - 1):
        (ax, ay), (bx, by), (cx, cy), (dx, dy) = ground[i], ground[i + 1], walls[i + 1], walls[i]
        colour = wall_colour((lap["speed"][i] - slowest) / (fastest - slowest),
                             abs(bx - ax) / math.hypot(bx - ax, by - ay))
        piece = (f'<g style="--i:{i};--c:{colour}"><path d="M{ax},{ay} {bx},{by} {cx},{cy} {dx},{dy}Z"/>'
                 f'<path class="edge" d="M{dx},{dy} {cx},{cy}"/></g>')
        pieces.append((ay + by, piece))
    data = {"seconds": lap["seconds"], "ground": ground, "top": walls,
            "speed": lap["speed"], "gear": lap["gear"]}
    minutes, seconds = divmod(lap["seconds"], 60)
    bottom = math.ceil(max(y for _, y in ground)) + 30
    above = math.ceil(max(0, max(fastest * height - y for _, y in ground)))  # room for any wall at full height
    return {
        "lap_view": f"0 0 {HERO_WIDTH} {bottom}",
        "lap_view_tall": f"0 {-above} {HERO_WIDTH} {bottom + above}",
        "lap_track": " ".join(f"{x},{y}" for x, y in ground),
        "lap_walls": "\n".join(piece for _, piece in sorted(pieces, key=lambda piece: piece[0])),
        "lap_data": json.dumps(data, separators=(",", ":")),
        "lap_name": escape(f"{lap['driver']}'s pole lap at {lap['circuit']} in {lap['year']}"),
        "lap_time": f"{int(minutes)}:{seconds:06.3f}",
    }


def asset_version() -> str:
    """Changes with the styles and scripts, so browsers never pair new pages with old ones."""
    files = (DOCS / "assets" / name for name in ("site.css", "site.js", "switch.js", "security.css", "security.js"))
    return hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:8]


def header(side: str, root: str, here: str = "") -> str:
    """The bar at the top of every page. `here` is the address of the page, to mark where the visitor is."""
    sides = []
    for name, home, words, icon in (("motorsport", "", "Motorsport", FLAG), ("security", "security/", "Cyber security", PADLOCK)):
        inside = f'<svg viewBox="0 0 20 16" aria-hidden="true">{icon}</svg>{words}'
        attributes = 'class="this-side" aria-current="true"' if name == side else f'class="portfolio-switch" data-to="{name}"'
        sides.append(f'<a {attributes} href="{root}{home}">{inside}</a>')
    html = fill("header.html", root=root, home=HOMES[side], list=LISTS[side], sides="\n".join(sides))
    if here.startswith("projects/"):
        html = html.replace('">Projects</a>', '" aria-current="true">Projects</a>')
    return html.strip()


def page(side: str, root: str, path: str, title: str, description: str,
         content: str, image: str = "assets/share.jpg", scripts: str = "") -> str:
    version = asset_version()
    if side == "security":
        look = dict(styles=f'<link rel="stylesheet" href="{root}assets/security.css?v={version}">\n',
                    credit="This is an independent student project.")
    else:
        look = dict(styles="", credit='Timing data comes through <a href="https://openf1.org">OpenF1</a>. '
                           "This is an independent student project, not associated with Formula 1 or any team.")
    return fill(
        "base.html", root=root, header=header(side, root, path), reach=reach(), content=content, scripts=scripts, **look,
        title=escape(title), description=escape(description),
        version=version, url=SITE_URL + path, image=SITE_URL + image,
    )


def about(folder: Path = TEMPLATES) -> str:
    """The About me section, with a LinkedIn button once about.json has a link."""
    details = json.loads((folder / "about.json").read_text(encoding="utf-8"))
    if not details["text"]:
        return ""
    link = details["linkedin"]
    if link and not re.match(r"https://([a-z]+\.)?linkedin\.com/in/[^/]+/?$", link):
        raise ValueError("about.json: linkedin must be a full profile address, https://www.linkedin.com/in/...")
    return fill("about.html", repo=REPO, linkedin=fill("linkedin.html", link=escape(link)) if link else "",
                text="\n".join(f'<p class="lead">{escape(p)}</p>' for p in details["text"]))


def linkedin() -> str:
    return json.loads((TEMPLATES / "about.json").read_text(encoding="utf-8"))["linkedin"]


def reach() -> str:
    """How to get in touch, at the foot of every page."""
    link = f'<a href="{escape(linkedin())}" rel="me">LinkedIn</a>' if linkedin() else ""
    return f'<p class="reach"><strong>Wyllie Blair</strong> {link} <a href="{REPO}">GitHub</a></p>'


def start_here(projects: list[dict]) -> str:
    """The few projects to read first, one for each kind of work."""
    picks = sorted((p for p in projects if "start" in p), key=lambda p: p["start"]["place"])
    items = "".join(
        f'<li><p class="figure"><b>{escape(p["row"]["figure"])}</b> {escape(p["row"]["measure"])}</p>'
        f'<div><h3><a href="projects/{p["slug"]}/">{escape(p["title"])}</a></h3>'
        f'<p>{escape(p["start"]["text"])}</p><p class="skill">{escape(p["start"]["skill"])}</p></div></li>' for p in picks)
    return (f'<section class="start slab"><header><h2>Start here</h2><span>Three to read first</span></header><ol>{items}</ol></section>'
            if picks else "")


def home_page(projects: list[dict]) -> str:
    content = fill(
        "home.html", about=about(), count=str(len(projects)), start=start_here(projects), boards=boards(projects),
        working_on=working_on("motorsport", "./"),
    )
    return page(
        "motorsport", "./", "", "Wyllie Blair | Motorsport data science",
        "Real race data, clear answers: when to pit, how fast tyres fade, and how much is down "
        "to the driver. A motorsport data science portfolio by Wyllie Blair.", content,
    )


def projects_page(projects: list[dict], security: list[dict]) -> str:
    """Every motorsport project on one page, in the order of a race weekend."""
    content = fill(
        "projects.html", count=str(len(projects)), jump=stage_links(projects), stages=stages(projects),
        tools=str(sum("demo" in p for p in projects)), security=str(len(security)),
    )
    return page("motorsport", "../", "projects/", "All projects | Wyllie Blair",
                f"All {len(projects)} of Wyllie Blair's motorsport data science projects, in the order of a race weekend.", content)


def course(projects: list[dict], index: int) -> str:
    """The projects beside the one being read, with its own part of the site open."""
    here = projects[index]
    groups = []
    for stage in dict.fromkeys(p.get("stage", "") for p in projects):
        links = "".join(f'<li><a href="../{p["slug"]}/"{" aria-current=\'page\'" if p is here else ""}>{escape(p["title"])}</a></li>'
                        for p in projects if p.get("stage", "") == stage)
        opened = " open" if stage == here.get("stage", "") else ""
        groups.append(f"<details{opened}><summary>{stage}</summary><ul>{links}</ul></details>" if stage else f"<ul>{links}</ul>")
    return "\n".join(groups)


def project_page(projects: list[dict], index: int) -> str:
    project, root = projects[index], "../../"
    body, sections = render_readme(project["folder"])
    body = fold(body.replace("</p>", "</p>\n" + terms(project.get("terms", [])), 1))  # after the answer
    if "plain" in project:
        body = f'<p class="plain"><strong>In plain words</strong> {escape(project["plain"])}</p>\n{body}'
    stage = project.get("stage", "")
    minutes = max(1, round(len(re.sub("<.+?>", " ", body).split()) / 220))
    actions = "".join(f'<a class="button" href="{escape(url)}">{escape(words)}</a> ' for url, words in tool_links(project, root))
    folder = project["folder"].relative_to(ROOT).as_posix()
    actions += f'<a class="button quiet" href="{REPO}/tree/main/{folder}">See the code on GitHub</a>'
    pager = []
    for label, i in (("Previous", index - 1), ("Next", index + 1)):
        if 0 <= i < len(projects):
            other = projects[i]
            pager.append(f'<a class="{label.lower()}" href="../{other["slug"]}/">'
                         f'<small>{label}</small>{escape(other["title"])}</a>')
    content = fill(
        "project.html", root=root, name=escape(project["title"]),
        question=escape(project["question"]), body=body, actions=actions, pager="\n".join(pager),
        tags=f'{pill(project)} <span>{minutes} minute read</span>', list=root + LISTS[project["side"]],
        crumb=f' / <a href="../#{stage_id(stage)}">{stage}</a>' if stage else "", board="Motorsport projects" if stage else "Cyber security projects",
        course=course(projects, index),
        drawing=fill("lap.html", **hero_lap()) if project["slug"] == "lap-comparison" else "",
        contents="\n".join(f'<li><a href="#{s["id"]}">{s["name"]}</a></li>' for s in sections),
    )
    return page(
        project["side"], root, f"projects/{project['slug']}/", f"{project['title']} | Wyllie Blair",
        project.get("finding", project["question"]), content, project.get("image", "assets/share.jpg"),
    )


def missing_page() -> str:
    """What GitHub Pages shows for a wrong address, at any depth, so its links start from the site's own root."""
    root = "/" + SITE_URL.split("/", 3)[3]
    content = ('<section class="missing in"><h1>That page isn\'t here</h1><p class="lead">It may have moved, or the address may have a typo.</p>'
               f'<p class="actions"><a class="button" href="{root}projects/">See all the projects</a></p></section>')
    return page("motorsport", root, "404.html", "Page not found | Wyllie Blair", "This page does not exist.", content)


def tool_page(html: str, tool: str, projects: list[dict]) -> str:
    """An interactive page with its header and its "how to use it" brought up to date. The rest is written by hand."""
    about_tool = load_tools()[tool]
    project = next(p for p in projects if p["slug"] == about_tool["project"])
    crumb = f'<p class="crumb"><a href="../{LISTS[project["side"]]}">All projects</a></p>'
    steps = "".join(f"<li>{escape(step, quote=False)}</li>" for step in about_tool["steps"])
    rule = f'<p class="rule"><strong>The rule:</strong> {escape(about_tool["rule"])}</p>\n' if "rule" in about_tool else ""
    help_text = (f'<ol class="how" aria-label="How to use it">{steps}</ol>\n{rule}'
                 f'<p class="behind"><a href="../projects/{project["slug"]}/">How it works, and how well it does</a></p>\n{terms(about_tool["words"])}')
    for name, block in {"header": header(project["side"], "../"), "crumb": crumb, "help": help_text}.items():
        html, found = re.subn(rf"(<!-- {name} -->\n).*?(<!-- /{name} -->)", lambda m, block=block: f"{m[1]}{block}\n{m[2]}", html, flags=re.DOTALL)
        if not found:
            raise ValueError(f"docs/{tool}/index.html needs <!-- {name} --> and <!-- /{name} -->")
    return html


def update_tools() -> int:
    """Rewrite the shared parts of every interactive page in place."""
    tools = load_tools()
    sides = [load_projects(side) for side in SIDES]
    for tool, about_tool in tools.items():
        projects = next(side for side in sides if any(p["slug"] == about_tool["project"] for p in side))
        path = DOCS / tool / "index.html"
        path.write_text(tool_page(path.read_text(encoding="utf-8"), tool, projects), encoding="utf-8")
    return len(tools)


def security_list(projects: list[dict]) -> str:
    """The finished cyber security projects, strongest first."""
    if not projects:
        return ('<p class="empty">None yet. Each one will get its own page here, '
                'with how it was tested and where it falls short.</p>')
    rows = "\n".join(row(p, "../") for p in projects)
    return f'<div class="rows"><ol>{rows}</ol></div>'


def security_page(projects: list[dict]) -> str:
    """The cyber security side of the portfolio, reached with the switch in the header."""
    return page(
        "security", "../", "security/", "Wyllie Blair | Cyber security",
        "The cyber security side of Wyllie Blair's portfolio: catch a break-in, fool a car's network and attack a honeypot.",
        fill("security.html", count=str(len(projects)), about=about(), working_on=working_on("security", "../"), finished=security_list(projects), **hero_lap()),
        scripts=f'<script src="../assets/security.js?v={asset_version()}"></script>\n',
    )


def build(out: Path = DOCS) -> list[Path]:
    """Write every page under out and return their paths."""
    projects, security = load_projects(), load_projects("security")
    pages = {out / "index.html": home_page(projects), out / "projects" / "index.html": projects_page(projects, security), out / "security" / "index.html": security_page(security)}
    for side in (projects, security):
        for i, project in enumerate(side):
            pages[out / "projects" / project["slug"] / "index.html"] = project_page(side, i)
    for path, html in pages.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")
    (out / "404.html").write_text(missing_page(), encoding="utf-8")
    return list(pages)


if __name__ == "__main__":
    print(f"Built {len(build())} pages in {DOCS.relative_to(ROOT)}/ and updated {update_tools()} interactive ones")
