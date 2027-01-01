"""Build the site in docs/ from the project folders.

Each projects/NN-slug/ folder needs a project.json (its card) and a README.md
(its page, served at projects/slug/). See the main README for the fields.
"""

import hashlib
import json
import re
import struct
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path

import markdown

from home_screen import capture, circuit, entries, rack, standings

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
TEMPLATES = ROOT / "scripts" / "templates"
REPO = "https://github.com/WyllieBlair/motorsport-data-science"
SITE_URL = "https://wyllieblair.github.io/motorsport-data-science/"
STATUSES = ["First results", "In progress", "Planned"]
WORK_STAGES = ["Idea", "Planned", "Building", "Testing", "Finished"]  # for the Working on sections
ACTIVE_TAGS = {"script", "style", "iframe", "object", "embed", "form", "base", "meta", "link", "svg", "math"}
REQUIRED = {"title", "order", "question", "status"}
SIDES = ("motorsport", "security")
HOMES = {"motorsport": "", "security": "security/"}
LISTS = {"motorsport": "#projects", "security": "security/#projects"}  # where each side lists its projects
NOT_CHARTS = {"race-futures.png", "juice-shop.png", "trackside-vision-frames.jpg", "control-room.png", "pit-wall.png", "strategy-simulator.png",
              "lap-comparison.png", "honeypot.png", "operations-centre.png", "larkspur-ctf.png", "race-engineer.png"}  # photos and pictures of dark pages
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
        if project["status"] == "First results" and not {"finding", "plain", "card"} <= project.keys():
            raise ValueError(f"{name} has results, so it needs a card, a finding and a plain summary")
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
    """A chart that opens full size, with its shape given so the page does not jump as it loads.

    The picture's title, in quotes after its address in the README, tells a newcomer how to read it and goes underneath."""
    name = DOCS / "assets" / Path(match[1]).name
    if name.suffix == ".svg":
        return drawing(name, match[0])
    size = ""
    if name.suffix == ".png" and name.exists():
        width, height = struct.unpack(">II", name.read_bytes()[16:24])
        size = f' width="{width}" height="{height}"'
    title = re.search(r' title="([^"]*)"', match[0])
    image = f'{match[0].replace(title[0], "") if title else match[0]}'.rstrip("/> ") + f"{size}>"
    reading = f'<small class="reading">{title[1]}</small>' if title else ""
    kind = "" if name.name in NOT_CHARTS else " chart-image"
    if (DOCS / "assets" / "phone" / name.name).exists():  # drawn again for a narrow screen
        phone = match[1].replace("assets/", "assets/phone/")
        return (f'<a class="zoom redrawn{kind}" href="{match[1]}"><picture><source media="(max-width:640px)" srcset="{phone}">'
                f'{image}</picture></a>{reading}')
    return f'<a class="zoom{kind}" href="{match[1]}">{image}</a>{reading}'


def drawing(name: Path, tag: str) -> str:
    """A line drawing, put in the page itself so that site.js can draw it stroke by stroke. Phones get the narrow copy."""
    title, alt = re.search(r' title="([^"]*)"', tag), re.search(r' alt="([^"]*)"', tag)
    wide, narrow = (file.read_text(encoding="utf-8").strip().replace("<svg ", f'<svg class="{kind}" aria-hidden="true" ', 1)
                    for file, kind in ((name, "wide"), (name.parent / "phone" / name.name, "narrow")))
    reading = f'<small class="reading">{title[1]}</small>' if title else ""
    return f'<span class="sheet" role="img" aria-label="{alt[1]}">{wide}{narrow}</span>{reading}'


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


def render_readme(folder: Path, opening: str = "") -> tuple[str, list[dict]]:
    """The README as HTML without its title and its question or opening line, plus its sections."""
    text = (folder / "README.md").read_text(encoding="utf-8")
    text = re.sub(r"\A# .+\n+(\*\*Question:\*\*.+\n+)?", "", text)
    if opening and not text.startswith(opening):
        raise ValueError(f"{folder.name}/README.md should start with the opening line in project.json")
    text = text.removeprefix(opening).lstrip()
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


def fold(name: str, part: str, leave: set[str]) -> str:
    """A section as it is, or folded under its heading, which keeps a page short on a phone."""
    if name in leave:
        return part
    heading, _, rest = part.partition("</h2>")
    return f'<details class="part"><summary>{heading}</h2></summary>{rest}</details>\n'


def heading_of(part: str) -> str:
    return unescape(re.sub("<.+?>", "", part.partition("</h2>")[0]))


def arrange(html: str, sections: list[dict], project: dict) -> tuple[str, list[dict]]:
    """Open a project page with what it does beside what it found, then whatever the project shows best, and end with its
    limits beside its next steps and sources. The README keeps its own order, and is where the commands to run it are.

    `first` in project.json is "picture" for the main picture or the name of a section. Without it the page goes on to
    why the project matters, which is the README's first section. `open` names the sections left open.
    """
    answer, *parts = re.split(r"(?=<h2 )", html)
    parts = {heading_of(part): part for part in parts}
    parts.pop("Reproduce it", None)
    answer = re.sub(r"\A<p><strong>(?:Answer|In short):</strong> (.)", lambda letter: f"<p>{letter[1].upper()}", answer)
    answer, _, rest = answer.partition("</p>")
    first, leave = project.get("first"), set(project.get("open", ()))
    if unknown := leave - parts.keys():
        raise ValueError(f"{project['slug']}: no section is called {', '.join(sorted(unknown))}")
    ends = {name: parts.pop(name) for name in ("Limits", "Next steps", "Sources") if name in parts}
    why = next(name for name in parts if name != first)
    top = [why] if first in (None, "picture") else [first, why]
    order = top + [name for name in parts if name not in top]
    body = {name: fold(name, parts[name], leave | {*top}) for name in order}
    begin = body.pop(top[0]) if first != "picture" else ""
    body = re.sub(r"(?:<details class=\"part\">.+?</details>\n(?=<details class=\"part\">|<h2 |\Z))+", lambda run: f'<div class="parts">{run[0]}</div>\n', "".join(body.values()), flags=re.S)
    limits = ends.pop("Limits")
    html = (f'<div class="opening"><p class="plain">{escape(project["plain"])}</p>\n{answer}</p></div>\n{begin}{rest}{body}'
            f'<div class="closing"><section>{limits}</section><section>{"".join(ends.values())}</section></div>')
    ids = {unescape(s["name"]): s for s in sections}
    return html, [ids[name] for name in [*order, "Limits", *ends]]


def slug(name: str) -> str:
    return name.lower().replace(" ", "-")


def definitions(words: list[str]) -> str:
    glossary = load_glossary()
    return "".join(f"<div><dt>{escape(t)}</dt><dd>{escape(glossary[t])}</dd></div>" for t in words)


def terms(words: list[str]) -> str:
    """The words a newcomer may not know, folded away."""
    return f'<details class="terms"><summary>Key terms</summary><dl>{definitions(words)}</dl></details>' if words else ""


def load_tools() -> dict[str, dict]:
    return json.loads((TEMPLATES / "tools.json").read_text(encoding="utf-8"))


def tool_links(project: dict, root: str) -> list[tuple[str, str]]:
    """Every interactive page of a project, its main one first: the address and the words for the link."""
    main = project.get("demo", "").strip("/")
    names = {tool: about_tool["name"] for tool, about_tool in load_tools().items() if about_tool["project"] == project["slug"]}
    names = {main: names.pop(main, project["title"]), **names} if main else names
    return [(f"{root}{tool}/", name) for tool, name in names.items()]


def opens(words: str) -> str:
    """The name of a tool inside a button. Names that start with initials, such as CAN, keep their capitals."""
    return f"Open {words[0].lower() + words[1:] if words[1:2].islower() else words}"


def working_on(side: str, root: str, folder: Path = TEMPLATES) -> str:
    """Work under way on one side of the portfolio: the stage each piece has reached and its end goal."""
    rows = []
    for work in json.loads((folder / "working-on.json").read_text(encoding="utf-8"))[side]:
        if work["stage"] not in WORK_STAGES:
            raise ValueError(f"working-on.json: stage must be one of {', '.join(WORK_STAGES)}")
        reached = WORK_STAGES.index(work["stage"]) + 1
        words = "Coming soon" if work.get("soon") else f'{work["stage"]}, stage {reached} of {len(WORK_STAGES)}'
        steps = "".join(f'<i{" class='on'" if i < reached else ""}></i>' for i in range(len(WORK_STAGES)))
        link = ""
        if "project" in work:
            project = json.loads((ROOT / "projects" / work["project"] / "project.json").read_text(encoding="utf-8"))
            link = (f'<a href="{root}projects/{work["project"].split("-", 1)[1]}/">'
                    f'Builds on: {escape(project["title"])}</a>')
        rows.append(f"""<details id="work-{len(rows) + 1}"><summary><h3>{escape(work["title"])}</h3>
<span class="reached"><span class="steps" aria-hidden="true">{steps}</span>{words}</span></summary>
<p>{escape(work["about"])}</p>
<h4>Now</h4><p>{escape(work["now"])}</p>
<h4>End goal</h4><p>{escape(work["goal"])}</p>{link}</details>""")
    return fill("working-on.html", rows="\n".join(rows))


def asset_version() -> str:
    """Changes with the styles and scripts, so browsers never pair new pages with old ones."""
    files = (DOCS / "assets" / name for name in ("site.css", "site.js"))
    return hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:8]


def header(side: str, root: str, here: str = "") -> str:
    """The bar at the top of every page. `here` is the address of the page, to mark where the visitor is."""
    sides = "\n".join(f'<a href="{root}{HOMES[name]}"{' aria-current="true"' if name == side else ""}>{words}</a>'
                      for name, words in (("motorsport", "Motorsport"), ("security", "Cyber security")))
    html = fill("header.html", root=root, home=HOMES[side], list=LISTS[side], sides=sides)
    if here.startswith("projects/"):
        html = html.replace('">Projects</a>', '" aria-current="true">Projects</a>')
    return html.strip()


def page(side: str, root: str, path: str, title: str, description: str,
         content: str, image: str = "assets/share.jpg") -> str:
    credit = "This is an independent student project."
    if side == "motorsport":
        credit = ('Timing data comes through <a href="https://openf1.org">OpenF1</a>, and track shapes from the '
                  '<a href="https://github.com/TUMFTM/racetrack-database">TUM racetrack database</a>. '
                  "This is an independent student project, not associated with Formula 1 or any team.")
    ground = " ".join(["paper"] * (path != "security/") + ["cyber"] * (side == "security"))
    return fill(
        "base.html", ground=ground, shade="#000000", root=root, header=header(side, root, path), reach=reach(), content=content, credit=credit,
        title=escape(title), description=escape(description),
        version=asset_version(), url=SITE_URL + path, image=SITE_URL + image,
    )


def about(side: str, folder: Path = TEMPLATES) -> str:
    """The About section of one side, with a LinkedIn link once about.json has a link."""
    details = json.loads((folder / "about.json").read_text(encoding="utf-8"))
    text = details["text"].get(side)
    if not text:
        return ""
    held = "".join(f"<li>{escape(q)}</li>" for q in details.get("qualifications", {}).get(side, []))
    link = details["linkedin"]
    if link and not re.match(r"https://([a-z]+\.)?linkedin\.com/in/[^/]+/?$", link):
        raise ValueError("about.json: linkedin must be a full profile address, https://www.linkedin.com/in/...")
    return fill("about.html", repo=REPO, linkedin=f'<a href="{escape(link)}" rel="me">LinkedIn</a>' if link else "",
                text="\n".join(f'<p>{escape(p)}</p>' for p in text),
                qualifications=f"<h3>Study and certificates</h3><ul>{held}</ul>" if held else "")


def intro(side: str) -> str:
    """Who made this, in a sentence or two under the name of each homepage."""
    details = json.loads((TEMPLATES / "about.json").read_text(encoding="utf-8"))
    return f'<p class="intro">{escape(details["intro"][side])}</p>'


def linkedin() -> str:
    return json.loads((TEMPLATES / "about.json").read_text(encoding="utf-8"))["linkedin"]


def reach() -> str:
    """How to get in touch, at the foot of every page."""
    link = f'<a href="{escape(linkedin())}" rel="me">LinkedIn</a>' if linkedin() else ""
    return f'<p class="reach"><strong>Wyllie Blair</strong> {link} <a href="{REPO}">GitHub</a></p>'


def home_page(side: str, projects: list[dict]) -> str:
    """The front page of one side: every project, then what is under way and who made it."""
    root = "./" if side == "motorsport" else "../"
    links = [tool_links(p, root) for p in projects]
    tools = sum(map(len, links))
    if side == "motorsport":
        heading, title = "Motorsport data science", "Wyllie Blair | Motorsport data science"
        description = f"{len(projects)} motorsport data science projects by Wyllie Blair, on race strategy, tyres, telemetry and drivers. {tools} tools run in your browser."
        opens = "".join(f'<li><a class="try" href="{escape(url)}">{escape(words)}</a></li>' for some in links for url, words in some)
        corners = entries(projects, json.loads((TEMPLATES / "working-on.json").read_text(encoding="utf-8"))[side], root)
        listed = (f'<section id="projects" aria-label="Projects"><div class="circuit" style="--rows:{(len(corners) + 1) // 2 * (len(corners) // 2)}"><header><h1>{heading}</h1>{intro(side)}</header>\n{circuit(corners)}\n{standings(corners)}</div>'
                  f'<section class="tools"><h2>Browser tools</h2><ul>{opens}</ul></section></section>')
    else:
        heading, title = "Cyber security", "Wyllie Blair | Cyber security"
        description = f"{len(projects)} cyber security projects by Wyllie Blair, on detecting attacks, testing systems and fixing them. {tools} tools run in your browser."
        listed = f'<header><h1>{heading}</h1>{intro(side)}{rack(len(projects))}</header>\n<section id="projects" aria-label="Projects">{capture(projects, root, links)}</section>'
    content = fill("home.html", projects=listed, working_on=working_on(side, root), about=about(side))
    return page(side, root, HOMES[side], title, description, content)


def moved_page(address: str = "../#projects", title: str = "All projects", words: str = "All projects are on the homepage") -> str:
    """What stays at an old address, so links to it still work. The list of projects once had its own page."""
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'">"""
            f'<meta http-equiv="refresh" content="0; url={escape(address)}"><title>{escape(title)} | Wyllie Blair</title></head>'
            f'<body><p><a href="{escape(address)}">{escape(words)}</a></p></body></html>\n')


def moved_projects(projects: list[dict]) -> dict[str, str]:
    """The old address of each project that is now part of another, with a page that leads to its section there."""
    pages = {}
    for project in projects:
        for old, section in project.get("replaces", {}).items():
            if old in pages or old in {p["slug"] for p in projects}:
                raise ValueError(f"{project['folder'].name}: {old} already has a page")
            pages[old] = moved_page(f"../{project['slug']}/#{section}", project["title"], f"This is now part of {project['title']}")
    return pages


def project_page(projects: list[dict], index: int) -> str:
    project, root = projects[index], "../../"
    body, sections = render_readme(project["folder"], project.get("opening", ""))
    body = body.replace("</p>", "</p>\n" + terms(project.get("terms", [])), 1)  # after the answer
    if "plain" in project:
        body, sections = arrange(body, sections, project)
    stage = project.get("stage", "")
    status = "" if project["status"] == "First results" else f'<p class="basis">{project["status"]}</p>'
    actions = "".join(f'<a class="button" href="{escape(url)}">{escape(opens(words))}</a> ' for url, words in tool_links(project, root))
    folder = project["folder"].relative_to(ROOT).as_posix()
    actions += f'<a class="button quiet" href="{REPO}/tree/main/{folder}">Code on GitHub</a>'
    pager = []
    for label, i in (("Previous", index - 1), ("Next", index + 1)):
        if 0 <= i < len(projects):
            other = projects[i]
            pager.append(f'<a class="{label.lower()}" href="../{other["slug"]}/">'
                         f'<small>{label}</small>{escape(other["title"])}</a>')
    content = fill(
        "project.html", root=root, name=escape(project["title"]),
        lead=escape(project.get("opening", project["question"])), body=body, actions=actions, pager="\n".join(pager),
        status=status, list=root + LISTS[project["side"]],
        crumb=f' / <a href="{root}#{slug(stage)}">{stage}</a>' if stage else "",
        contents="\n".join(f'<li><a href="#{s["id"]}">{s["name"]}</a></li>' for s in sections),
    )
    return page(
        project["side"], root, f"projects/{project['slug']}/", f"{project['title']} | Wyllie Blair",
        project.get("finding", project["question"]), content, project.get("image", "assets/share.jpg"),
    )


def missing_page() -> str:
    """What GitHub Pages shows for a wrong address, at any depth, so its links start from the site's own root."""
    root = "/" + SITE_URL.split("/", 3)[3]
    content = ('<section class="missing in"><h1>Page not found</h1><p class="lead">It may have moved, or the address may have a typo.</p>'
               f'<p class="actions"><a class="button" href="{root}#projects">See all projects</a></p></section>')
    return page("motorsport", root, "404.html", "Page not found | Wyllie Blair", "This page does not exist.", content)


def skeleton(rows: list[list], where: str = "") -> str:
    """Grey blocks that stand in for a tool while its data loads. Each row lists its blocks as a share of the width,
    a height in pixels and, for a table, "rows". A height of 0 leaves a gap."""
    lines = []
    for n, row in enumerate(rows):
        blocks = "".join(f'<i style="--w:{wide};--h:{high}px"{f' class="{" ".join([*(["tall"] if high > 100 else []), *kind])}"' if high > 100 or kind else ""}></i>'
                         for wide, high, *kind in row)
        lines.append(f'<div style="--n:{n}">{blocks}</div>')
    return f'<div class="skeleton{where}" aria-hidden="true">{"".join(lines)}</div>'


def tool_page(html: str, tool: str, projects: list[dict]) -> str:
    """An interactive page with its header and its "how to use it" brought up to date. The rest is written by hand."""
    about_tool = load_tools()[tool]
    project = next(p for p in projects if p["slug"] == about_tool["project"])
    crumb = f'<p class="crumb"><a href="../{LISTS[project["side"]]}">All projects</a></p>'
    steps = "".join(f"<li>{escape(step, quote=False)}</li>" for step in about_tool["steps"])
    rule = f'<p class="rule"><strong>The rule:</strong> {escape(about_tool["rule"])}</p>\n' if "rule" in about_tool else ""
    section = f'#{about_tool["section"]}' if "section" in about_tool else ""
    rest = re.sub(r"<!-- help -->.*?<!-- /help -->", "", html, flags=re.DOTALL)  # most pages link to their project further down
    behind = "" if f'href="../projects/{project["slug"]}/' in rest else f'<p class="behind"><a href="../projects/{project["slug"]}/{section}">Method and test results</a></p>\n'
    help_text = (f'<p class="why">{escape(about_tool["why"], quote=False)}</p>\n'
                 f'<details class="guide"><summary>How to use it, and key terms</summary>\n'
                 f'<ol class="how" aria-label="How to use it">{steps}</ol>\n{rule}{behind}'
                 f'<dl class="words">{definitions(about_tool["words"])}</dl></details>')
    blocks = {"header": header(project["side"], "../"), "crumb": crumb, "help": help_text}
    if "waiting" in about_tool:
        blocks["waiting"] = skeleton(about_tool["waiting"], "" if 'id="message"' in html else " inside")
    for name, block in blocks.items():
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


def build(out: Path = DOCS) -> list[Path]:
    """Write every page under out and return their paths."""
    projects, security = load_projects(), load_projects("security")
    pages = {out / "index.html": home_page("motorsport", projects), out / "security" / "index.html": home_page("security", security)}
    for side in (projects, security):
        for i, project in enumerate(side):
            pages[out / "projects" / project["slug"] / "index.html"] = project_page(side, i)
    for path, html in pages.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")
    (out / "404.html").write_text(missing_page(), encoding="utf-8")
    (out / "projects" / "index.html").write_text(moved_page(), encoding="utf-8")
    for old, html in moved_projects([*projects, *security]).items():
        (out / "projects" / old).mkdir(exist_ok=True)
        (out / "projects" / old / "index.html").write_text(html, encoding="utf-8")
    return list(pages)


if __name__ == "__main__":
    print(f"Built {len(build())} pages in {DOCS.relative_to(ROOT)}/ and updated {update_tools()} interactive ones")
