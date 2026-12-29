"""Build docs/index.html and the project table in README.md from projects.json.

A project may add "finding" (one sentence), "image" (a file in docs/) and "alt"
once it has a result. The first project with a finding leads the site.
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
    return f"""<div class="feature"><div>
<p>{escape(project["status"])} · {escape(project["skill"])}</p>
<h2>{escape(project["title"])}</h2>
<p class="big">{escape(project.get("finding", project["question"]))}</p>
<a class="button" href="{link(project)}">Read the method and code</a>
</div>{image}</div>"""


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
    started = [p for p in projects if "path" in p]
    lead = next((p for p in started if "finding" in p), started[0])

    page = (ROOT / "scripts/template.html").read_text()
    page = page.replace("{{feature}}", feature(lead)).replace("{{repo}}", REPO)
    page = page.replace("{{items}}", "\n".join(item(p) for p in projects if p is not lead))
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
