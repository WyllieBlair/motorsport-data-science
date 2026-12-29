import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from build_site import DOCS, build, load_projects, site_link  # noqa: E402


def test_every_project_folder_gets_a_page(tmp_path):
    pages = {p.parent.name for p in build(tmp_path) if p.parent != tmp_path}
    folders = [p for p in (ROOT / "projects").iterdir() if (p / "README.md").exists()]
    assert pages == {p.name.split("-", 1)[1] for p in folders}


def test_internal_links_and_images_exist(tmp_path):
    for page in build(tmp_path):
        for target in re.findall(r'(?:href|src)="([^"]+)"', page.read_text(encoding="utf-8")):
            path, _, anchor = target.partition("#")
            path = path.partition("?")[0]
            if ":" in path:
                continue
            full = (page.parent / path).resolve() if path else page
            if full.is_dir():
                full /= "index.html"
            if not full.exists():  # static files are not copied to tmp_path
                full = DOCS / full.relative_to(tmp_path.resolve())
                if full.is_dir():
                    full /= "index.html"
            assert full.exists(), f"{page}: {target}"
            if anchor:
                assert f'id="{anchor}"' in full.read_text(encoding="utf-8"), f"{page}: {target}"


def test_planned_projects_show_no_results():
    for project in load_projects():
        if project["status"] == "Planned":
            assert "finding" not in project
            assert "**Answer:** none yet" in (project["folder"] / "README.md").read_text(encoding="utf-8")


def test_readme_links_become_site_links():
    folder = ROOT / "projects" / "07-strategy-simulator"
    assert site_link("../04-tyre-degradation", folder) == "../tyre-degradation/"
    assert site_link("../../docs/simulator/index.html", folder) == "../../simulator/"
    assert site_link("results/order-2025.csv", folder).startswith("https://github.com/")


def test_main_readme_lists_every_project():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert all(f"(projects/{p['folder'].name})" in text for p in load_projects())


def test_built_pages_load_nothing_from_other_sites(tmp_path):
    for page in build(tmp_path):
        html = page.read_text(encoding="utf-8")
        assert "default-src 'self'" in html
        loaded = re.findall(r'<(?:script|img|iframe)\b[^>]*\bsrc="([^"]+)"|<link\b[^>]*\bhref="([^"]+)"', html)
        assert not [url for pair in loaded for url in pair if re.match(r"(https?:)?//", url)], page


def test_homepage_draws_the_whole_lap(tmp_path):
    build(tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    lap = json.loads(re.search(r'id="lap-data">(.+?)</script>', html)[1])
    assert len(lap["ground"]) == len(lap["top"]) == len(lap["speed"]) == len(lap["gear"])
    assert html.count('class="edge"') == len(lap["speed"]) - 1
