"""Build the site in docs/ from the project folders.

Each projects/NN-slug/ folder needs a project.json (its card) and a README.md
(its page, served at projects/slug/). See the main README for the fields.
"""

import json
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
REQUIRED = {"title", "level", "skill", "question", "status"}


def fill(template: str, **values: str) -> str:
    text = (TEMPLATES / template).read_text(encoding="utf-8")
    return re.sub(r"\{\{(\w+)\}\}", lambda match: values[match[1]], text)


def load_projects() -> list[dict]:
    """All projects: results first, led by those with a demo, then by number."""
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
        project["folder"] = path.parent
        project["slug"] = path.parent.name.split("-", 1)[1]
        projects.append(project)
    return sorted(projects, key=lambda p: (STATUSES.index(p["status"]), "demo" not in p, p["folder"]))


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
    html = html.replace("<table>", '<div class="scroll" tabindex="0"><table>')
    html = html.replace("</table>", "</table></div>")
    return html, converter.toc_tokens


def pill(project: dict) -> str:
    kind = project["status"].lower().replace(" ", "-")
    return f'<span class="pill {kind}">{escape(project["status"])}</span>'


def feature(project: dict) -> str:
    image = demo = ""
    url = f"projects/{project['slug']}/"
    if "image" in project:
        image = (f'<a class="shot" href="{url}" tabindex="-1">'
                 f'<img src="{escape(project["image"])}" alt="{escape(project["alt"])}"></a>')
    if "demo" in project:
        demo = f'<a class="button" href="{escape(project["demo"])}">Try it</a> '
    quiet = " quiet" if demo else ""
    return f"""<article class="feature"><div>
<h3>{escape(project["title"])}</h3>
<p>{escape(project["finding"])}</p>
<p class="actions">{demo}<a class="button{quiet}" href="{url}">Read the project</a></p>
</div>{image}</article>"""


def card(project: dict) -> str:
    return (
        f'<li class="card" data-skill="{escape(project["skill"])}">{pill(project)}'
        f'<h3><a href="projects/{project["slug"]}/">{escape(project["title"])}</a></h3>'
        f'<p>{escape(project["question"])}</p>'
        f'<small>{escape(project["skill"])}, {escape(project["level"].lower())}</small></li>'
    )


def menu(projects: list[dict], root: str) -> str:
    groups = []
    for status in STATUSES:
        links = "".join(
            f'<li><a href="{root}projects/{p["slug"]}/">{escape(p["title"])}</a></li>'
            for p in projects if p["status"] == status
        )
        if links:
            groups.append(f"<div><strong>{status}</strong><ul>{links}</ul></div>")
    return "\n".join(groups)


def page(projects: list[dict], root: str, path: str, title: str, description: str,
         content: str, image: str = "assets/strategy-simulator.png") -> str:
    return fill(
        "base.html", root=root, menu=menu(projects, root), content=content, repo=REPO,
        title=escape(title), description=escape(description),
        url=SITE_URL + path, image=SITE_URL + image,
    )


def home_page(projects: list[dict]) -> str:
    skills = sorted({p["skill"] for p in projects})
    filters = ['<button type="button" data-filter="" aria-pressed="true">All</button>'] + [
        f'<button type="button" data-filter="{escape(s)}" aria-pressed="false">{escape(s)}</button>'
        for s in skills
    ]
    content = fill(
        "home.html", count=str(len(projects)), filters="\n".join(filters),
        features="\n".join(feature(p) for p in projects if "finding" in p),
        cards="\n".join(map(card, projects)),
    )
    return page(
        projects, "./", "", "Wyllie Blair | Motorsport data science",
        "Motorsport data science portfolio by Wyllie Blair: race strategy, car performance "
        "and data engineering projects with open code.", content,
    )


def project_page(projects: list[dict], index: int) -> str:
    project, root = projects[index], "../../"
    body, sections = render_readme(project["folder"])
    actions = ""
    if "demo" in project:
        actions = f'<a class="button" href="{root}{escape(project["demo"])}">Try it</a> '
    folder = project["folder"].relative_to(ROOT).as_posix()
    actions += f'<a class="button quiet" href="{REPO}/tree/main/{folder}">View the files on GitHub</a>'
    pager = []
    for label, i in (("Previous", index - 1), ("Next", index + 1)):
        if 0 <= i < len(projects):
            other = projects[i]
            pager.append(f'<a class="{label.lower()}" href="../{other["slug"]}/">'
                         f'<small>{label}</small>{escape(other["title"])}</a>')
    content = fill(
        "project.html", root=root, name=escape(project["title"]),
        question=escape(project["question"]), body=body, actions=actions, pager="\n".join(pager),
        tags=f'{pill(project)} {escape(project["skill"])}, {escape(project["level"].lower())}',
        contents="\n".join(f'<li><a href="#{s["id"]}">{s["name"]}</a></li>' for s in sections),
    )
    return page(
        projects, root, f"projects/{project['slug']}/", f"{project['title']} | Wyllie Blair",
        project["question"], content, project.get("image", "assets/strategy-simulator.png"),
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
