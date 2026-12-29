"""Build the site in docs/ from the project folders.

Each projects/NN-slug/ folder needs a project.json (its card) and a README.md
(its page, served at projects/slug/). See the main README for the fields.
"""

import hashlib
import json
import math
import re
from html import escape
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
TEMPLATES = ROOT / "scripts" / "templates"
REPO = "https://github.com/WyllieBlair/motorsport-data-science"
SITE_URL = "https://wyllieblair.github.io/motorsport-data-science/"
STATUSES = ["First results", "In progress", "Planned"]
HERO_WIDTH = 1200
SPEED_COLOURS = [(15, 90, 108), (95, 167, 181), (239, 220, 174), (242, 166, 26)]  # slow to fast
REQUIRED = {"title", "order", "skill", "question", "status"}
FEATURED = 3  # projects with a large panel on the homepage


def fill(template: str, **values: str) -> str:
    text = (TEMPLATES / template).read_text(encoding="utf-8")
    return re.sub(r"\{\{(\w+)\}\}", lambda match: values[match[1]], text)


def load_glossary() -> dict[str, str]:
    return json.loads((TEMPLATES / "glossary.json").read_text(encoding="utf-8"))


def load_projects() -> list[dict]:
    """All projects: results first, then in the order the project cards give."""
    glossary = load_glossary()
    projects = []
    for path in sorted((ROOT / "projects").glob("*/project.json")):
        project = json.loads(path.read_text(encoding="utf-8"))
        name = path.relative_to(ROOT)
        if missing := REQUIRED - project.keys():
            raise ValueError(f"{name} is missing {', '.join(sorted(missing))}")
        if project["status"] not in STATUSES:
            raise ValueError(f"{name}: status must be one of {', '.join(STATUSES)}")
        if project["status"] == "First results" and "finding" not in project:
            raise ValueError(f"{name} has results, so it needs a finding")
        if "image" in project and "alt" not in project:
            raise ValueError(f"{name}: the image needs alt text")
        if unknown := set(project.get("terms", [])) - glossary.keys():
            raise ValueError(f"{name}: add {', '.join(sorted(unknown))} to glossary.json")
        project["folder"] = path.parent
        project["slug"] = path.parent.name.split("-", 1)[1]
        projects.append(project)
    return sorted(projects, key=lambda p: (STATUSES.index(p["status"]), p["order"], p["folder"]))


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
    if (home / "project.json").exists():
        return f"../{home.name.split('-', 1)[1]}/{hash_}{anchor}"
    kind = "tree" if full.is_dir() else "blob"
    return f"{REPO}/{kind}/main/{local.as_posix()}{hash_}{anchor}"


def render_readme(folder: Path) -> tuple[str, list[dict]]:
    """The README as HTML without its title and question, plus its sections."""
    text = (folder / "README.md").read_text(encoding="utf-8")
    text = re.sub(r"\A# .+\n+(\*\*Question:\*\*.+\n+)?", "", text)
    converter = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists", "toc"])
    html = converter.convert(text)
    html = re.sub(
        r'(<(?:a|img)\b[^>]*?\b(?:href|src)=")([^"]+)"',
        lambda match: f'{match[1]}{site_link(match[2], folder)}"', html,
    )
    html = re.sub(r'<img [^>]*?src="([^"]+)"[^>]*>', r'<a class="zoom" href="\1">\g<0></a>', html)  # opens full size
    html = html.replace("<table>", '<div class="scroll" tabindex="0"><table>')
    html = html.replace("</table>", "</table></div>")
    html = re.sub(  # long cells wrap, short ones such as "0.04 to 0.08" stay whole
        r"<td>(.*?)</td>",
        lambda cell: f'<td class="long">{cell[1]}</td>' if len(re.sub("<.+?>", "", cell[1])) > 34 else cell[0], html,
    )
    return html, converter.toc_tokens


def pill(project: dict) -> str:
    """A label for a project that can be tried, or that has no results yet."""
    label = "Interactive" if "demo" in project else project["status"]
    if label == "First results":
        return ""
    return f'<span class="pill {label.lower().replace(" ", "-")}">{label}</span>'


def terms(project: dict) -> str:
    """The words a newcomer may not know, folded away under the answer."""
    if not project.get("terms"):
        return ""
    glossary = load_glossary()
    entries = "".join(f"<div><dt>{escape(t)}</dt><dd>{escape(glossary[t])}</dd></div>" for t in project["terms"])
    return f'<details class="terms"><summary>Key terms explained</summary><dl>{entries}</dl></details>'


def feature(project: dict) -> str:
    url = f"projects/{project['slug']}/"
    first, image = url, ""
    actions = f'<a class="button" href="{url}">Read the project</a>'
    if "demo" in project:
        first = escape(project["demo"])
        actions = (f'<a class="button" href="{first}">Try it</a>\n'
                   f'<a class="button quiet" href="{url}">Read the project</a>')
    if "image" in project:
        image = (f'<a class="shot" href="{first}" tabindex="-1">'
                 f'<img src="{escape(project["image"])}" alt="{escape(project["alt"])}"></a>')
    return f"""<article class="feature" data-skill="{escape(project["skill"])}"><div>{pill(project)}
<h3>{escape(project["title"])}</h3>
<p>{escape(project.get("finding", project["question"]))}</p>
<p class="actions">{actions}</p>
</div>{image}</article>"""


def card(project: dict) -> str:
    image = ""
    if "image" in project:
        image = (f'<span class="thumb"><img src="{escape(project["image"])}" '
                 f'alt="{escape(project["alt"])}" loading="lazy"></span>')
    return (
        f'<li class="card" data-skill="{escape(project["skill"])}" '
        f'style="view-transition-name:card-{project["slug"]}">{image}<div>{pill(project)}'
        f'<h3><a href="projects/{project["slug"]}/">{escape(project["title"])}</a></h3>'
        f'<p>{escape(project.get("finding", project["question"]))}</p>'
        f'<small>{escape(project["skill"])}</small></div></li>'
    )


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
    return {
        "lap_view": f"0 0 {HERO_WIDTH} {math.ceil(max(y for _, y in ground)) + 30}",
        "lap_track": " ".join(f"{x},{y}" for x, y in ground),
        "lap_walls": "\n".join(piece for _, piece in sorted(pieces, key=lambda piece: piece[0])),
        "lap_data": json.dumps(data, separators=(",", ":")),
        "lap_name": escape(f"{lap['driver']}'s pole lap at {lap['circuit']} in {lap['year']}"),
        "lap_time": f"{int(minutes)}:{seconds:06.3f}",
    }


def speed_trace() -> str:
    """The same lap's speed as a flat line, for the top of project pages."""
    speed = json.loads((TEMPLATES / "hero-lap.json").read_text(encoding="utf-8"))["speed"]
    return " ".join(f"{i * 1200 / (len(speed) - 1):.1f},{116 - v * 0.33:.1f}" for i, v in enumerate(speed))


def menu(projects: list[dict], root: str) -> str:
    groups = []
    for skill in sorted({p["skill"] for p in projects}):
        links = "".join(
            f'<li><a href="{root}projects/{p["slug"]}/">{escape(p["title"])}</a></li>'
            for p in projects if p["skill"] == skill
        )
        groups.append(f"<div><strong>{escape(skill)}</strong><ul>{links}</ul></div>")
    return "\n".join(groups)


def asset_version() -> str:
    """Changes with the styles and scripts, so browsers never pair new pages with old ones."""
    files = (DOCS / "assets" / name for name in ("site.css", "site.js"))
    return hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:8]


def page(projects: list[dict], root: str, path: str, title: str, description: str,
         content: str, image: str = "assets/share.jpg") -> str:
    return fill(
        "base.html", root=root, menu=menu(projects, root), content=content, repo=REPO,
        title=escape(title), description=escape(description),
        version=asset_version(), url=SITE_URL + path, image=SITE_URL + image,
    )


def about(folder: Path = TEMPLATES) -> str:
    """The About me section, with a LinkedIn button once about.json has a link."""
    details = json.loads((folder / "about.json").read_text(encoding="utf-8"))
    if not details["text"]:
        return ""
    link = details["linkedin"]
    if link and not re.match(r"https://([a-z]+\.)?linkedin\.com/in/[^/]+/?$", link):
        raise ValueError("about.json: linkedin must be a full profile address, https://www.linkedin.com/in/...")
    return fill("about.html", linkedin=fill("linkedin.html", link=escape(link)) if link else "",
                text="\n".join(f'<p class="lead">{escape(p)}</p>' for p in details["text"]))


def home_page(projects: list[dict]) -> str:
    skills = sorted({p["skill"] for p in projects})
    filters = ['<button type="button" data-filter="" aria-pressed="true">All</button>'] + [
        f'<button type="button" data-filter="{escape(s)}" aria-pressed="false">{escape(s)}</button>'
        for s in skills
    ]
    section = about()
    content = fill(
        "home.html", about=section, name='<a href="#about">Wyllie Blair</a>' if section else "Wyllie Blair",
        count=str(len(projects)), filters="\n".join(filters),
        features="\n".join(map(feature, projects[:FEATURED])),
        cards="\n".join(map(card, projects[FEATURED:])), **hero_lap(),
    )
    return page(
        projects, "./", "", "Wyllie Blair | Motorsport data science",
        "Real race data, clear answers: when to pit, how fast tyres fade, and how much is down "
        "to the driver. A motorsport data science portfolio by Wyllie Blair.", content,
    )


def project_page(projects: list[dict], index: int) -> str:
    project, root = projects[index], "../../"
    body, sections = render_readme(project["folder"])
    body = body.replace("</p>", "</p>\n" + terms(project), 1)  # after the answer
    actions = ""
    if "demo" in project:
        actions = f'<a class="button" href="{root}{escape(project["demo"])}">Try it</a> '
    folder = project["folder"].relative_to(ROOT).as_posix()
    actions += f'<a class="button quiet" href="{REPO}/tree/main/{folder}">See the code on GitHub</a>'
    pager = []
    for label, i in (("Previous", index - 1), ("Next", index + 1)):
        if 0 <= i < len(projects):
            other = projects[i]
            pager.append(f'<a class="{label.lower()}" href="../{other["slug"]}/">'
                         f'<small>{label}</small>{escape(other["title"])}</a>')
    content = fill(
        "project.html", root=root, trace=speed_trace(), name=escape(project["title"]),
        question=escape(project["question"]), body=body, actions=actions, pager="\n".join(pager), slug=project["slug"],
        tags=f'{pill(project)} {escape(project["skill"])}',
        contents="\n".join(f'<li><a href="#{s["id"]}">{s["name"]}</a></li>' for s in sections),
    )
    return page(
        projects, root, f"projects/{project['slug']}/", f"{project['title']} | Wyllie Blair",
        project["question"], content, project.get("image", "assets/share.jpg"),
    )


def build(out: Path = DOCS) -> list[Path]:
    """Write every page under out and return their paths."""
    projects = load_projects()
    pages = {out / "index.html": home_page(projects)}
    for i, project in enumerate(projects):
        pages[out / "projects" / project["slug"] / "index.html"] = project_page(projects, i)
    for path, html in pages.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")
    return list(pages)


if __name__ == "__main__":
    print(f"Built {len(build())} pages in {DOCS.relative_to(ROOT)}/")
