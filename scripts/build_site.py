"""Build docs/index.html and the project table in README.md from projects.json.

Once a project has a result, add "finding" (one sentence), "image" (a file in
docs/), "alt" and, if it has a page of its own in docs/, "demo". Projects with a
finding are featured in file order.
"""

import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).parents[1]
REPO = "https://github.com/WyllieBlair/motorsport-data-science"
START, END = "<!-- projects:start -->", "<!-- projects:end -->"


def link(project: dict) -> str:
    return f"{REPO}/tree/main/{project['path']}"


def feature(project: dict) -> str:
    image = ""
    if project.get("image"):
        image = f'<img src="{escape(project["image"])}" alt="{escape(project["alt"])}">'
    demo = ""
    if project.get("demo"):
        demo = f'<a class="button" href="{escape(project["demo"])}">Try it</a> '
    return f"""<section class="band"><div class="in feature"><div>
<p>{escape(project["status"])} · {escape(project["skill"])}</p>
<h2>{escape(project["title"])}</h2>
<p class="big">{escape(project["finding"])}</p>
{demo}<a class="button" href="{link(project)}">Read the method and code</a>
</div>{image}</div></section>"""


def item(project: dict) -> str:
    title = escape(project["title"])
    if "path" in project:
        title = f'<a href="{link(project)}">{title}</a>'
    return (
        f"<li><h3>{title}</h3><p>{escape(project['question'])}</p>"
        f"<small>{escape(project['skill'])} · {escape(project['status'])}</small></li>"
    )


def main() -> None:
    projects = json.loads((ROOT / "scripts/projects.json").read_text())
    featured = [p for p in projects if "finding" in p]

    page = (ROOT / "scripts/template.html").read_text()
    page = page.replace("{{features}}", "\n".join(map(feature, featured))).replace("{{repo}}", REPO)
    page = page.replace("{{items}}", "\n".join(item(p) for p in projects if p not in featured))
    (ROOT / "docs/index.html").write_text(page)

    rows = ["| Project | Question | Status |", "|---|---|---|"]
    for p in projects:
        title = f"[{p['title']}]({p['path']})" if "path" in p else p["title"]
        rows.append(f"| {title} | {p['question']} | {p['status']} |")
    readme = (ROOT / "README.md").read_text()
    before, rest = readme.split(START)
    after = rest.split(END)[1]
    table = "\n".join(rows)
    (ROOT / "README.md").write_text(f"{before}{START}\n{table}\n{END}{after}")


if __name__ == "__main__":
    main()
