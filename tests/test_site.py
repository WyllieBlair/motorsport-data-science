import json
import math
import re
import sys
from html import unescape
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from build_site import DOCS, SIDES, about, build, load_glossary, load_projects, project_page, render_readme, site_link, tool_page  # noqa: E402


BUILT = ("security", "projects")  # made by the build, unlike the other folders in docs/


def side_of(html):
    return "security" if re.search(r'aria-current="true">Cyber security</a>', html) else "motorsport"


def both_sides():
    return [project for side in SIDES for project in load_projects(side)]


def test_every_project_folder_gets_a_page(tmp_path):
    pages = {p.parent.name for p in build(tmp_path) if p.parent.parent.name == "projects"}
    folders = [p for p in (ROOT / "projects").iterdir()
               if not json.loads((p / "project.json").read_text(encoding="utf-8")).get("archived")]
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
            if anchor and full.parent.name not in ("control-room", "lap-comparison"):  # there it names a race, drivers or laps
                assert f'id="{anchor}"' in full.read_text(encoding="utf-8"), f"{page}: {target}"


def test_interactive_pages_do_not_inherit_homepage_styles():
    def classes(path):
        return set(re.findall(r"^(?:\.panel )?\.([\w-]+)(?:::\w+)?\{", path.read_text(encoding="utf-8"), re.M))

    shared = classes(DOCS / "assets" / "site.css") - {"panel", "button", "title"}  # meant to be adjusted
    for path in DOCS.glob("*/*.css"):
        if path.parent.name != "assets":
            assert not classes(path) & shared, f"{path}: rename the class, site.css already styles it"


def test_wrong_addresses_get_a_page_that_works_at_any_depth(tmp_path):
    build(tmp_path)
    html = (tmp_path / "404.html").read_text(encoding="utf-8")
    links = re.findall(r'(?:href|src)="([^"]+)"', html)
    assert links and all(re.match(r"/motorsport-data-science/|https://|#main$", link) for link in links)


def test_planned_projects_show_no_results():
    for project in both_sides():
        if project["status"] == "Planned":
            assert "finding" not in project
            assert "**Answer:** none yet" in (project["folder"] / "README.md").read_text(encoding="utf-8")


def test_readme_links_become_site_links():
    folder = ROOT / "projects" / "20-pit-stop-prediction"
    assert site_link("../04-tyres-and-race-pace", folder) == "../tyres-and-race-pace/"
    assert site_link("../23-control-room/README.md#how-i-built-it", folder) == "../control-room/#how-i-built-it"
    assert site_link("../23-control-room/pit-wall", folder).startswith("https://github.com/")  # the notes for one part
    assert site_link("../../docs/simulator/index.html", folder) == "../../simulator/"
    assert site_link("../08-safety-car-probability", folder).startswith("https://github.com/")  # archived
    assert site_link("results/scores.csv", folder).startswith("https://github.com/")


def test_main_readme_lists_every_project():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert all(f"(projects/{p['folder'].name})" in text for p in both_sides())


def test_built_pages_load_nothing_from_other_sites(tmp_path):
    for page in build(tmp_path):
        html = page.read_text(encoding="utf-8")
        assert "default-src 'self'" in html
        loaded = re.findall(r'<(?:script|img|iframe)\b[^>]*\bsrc="([^"]+)"|<link\b[^>]*\bhref="([^"]+)"', html)
        assert not [url for pair in loaded for url in pair if re.match(r"(https?:)?//", url)], page


def test_each_side_lists_every_project_once_in_order(tmp_path):
    build(tmp_path)
    for side, page in (("motorsport", "index.html"), ("security", "security/index.html")):
        projects = load_projects(side)
        assert len({p["order"] for p in projects}) == len(projects)
        html = (tmp_path / page).read_text(encoding="utf-8").partition('id="projects"')[2]
        assert [unescape(t) for t in re.findall(r"<h[34]><a [^>]*>([^<]+)", html)] == [p["title"] for p in projects]


def test_the_old_address_of_the_list_leads_to_the_new_one(tmp_path):
    build(tmp_path)
    assert "url=../#projects" in (tmp_path / "projects" / "index.html").read_text(encoding="utf-8")


def test_addresses_of_combined_projects_lead_to_their_section(tmp_path):
    build(tmp_path)
    old = {slug: (p["slug"], section) for p in both_sides() for slug, section in p.get("replaces", {}).items()}
    assert len(old) == 15
    for slug, (new, section) in old.items():
        assert f'url=../{new}/#{section}"' in (tmp_path / "projects" / slug / "index.html").read_text(encoding="utf-8")
        assert f'id="{section}"' in (tmp_path / "projects" / new / "index.html").read_text(encoding="utf-8"), slug


def test_interactive_pages_link_to_sections_that_exist(tmp_path):
    build(tmp_path)
    for page in DOCS.glob("*/index.html"):
        if page.parent.name not in BUILT:
            for slug, section in re.findall(r'href="\.\./projects/([\w-]+)/#?([^"]*)"', page.read_text(encoding="utf-8")):
                html = (tmp_path / "projects" / slug / "index.html").read_text(encoding="utf-8")
                assert 'http-equiv="refresh"' not in html, f"{page}: links to an old address"
                assert not section or f'id="{section}"' in html, f"{page}: {section}"


def test_notes_for_each_part_link_to_files_that_exist():
    """These stay on GitHub, so the build never reads them."""
    for notes in (ROOT / "projects").glob("*/*/README.md"):
        for target in re.findall(r"\]\(([^)\s#]+)", notes.read_text(encoding="utf-8")):
            assert ":" in target or (notes.parent / target).exists(), f"{notes}: {target}"
        if "replaces" in json.loads((notes.parents[1] / "project.json").read_text(encoding="utf-8")):
            assert "](../README.md)" in notes.read_text(encoding="utf-8"), notes


def test_newcomers_get_every_term_explained(tmp_path):
    build(tmp_path)
    used = set()
    for project in both_sides():
        html = (tmp_path / "projects" / project["slug"] / "index.html").read_text(encoding="utf-8")
        assert project["terms"]
        assert all(f"<dt>{term}</dt>" in html for term in project["terms"])
        used.update(project["terms"])
    assert used == set(load_glossary())


def test_nested_lists_are_not_run_together(tmp_path):
    for page in build(tmp_path):
        assert not re.search(r"<li>(?:(?!</li>|<ul>).)*\n\s*- ", page.read_text(encoding="utf-8"), re.S), page


def test_linkedin_link_appears_only_with_a_link(tmp_path):
    def section(**details):
        (tmp_path / "about.json").write_text(json.dumps(details), encoding="utf-8")
        return about("motorsport", tmp_path)

    link = "https://www.linkedin.com/in/example"
    assert section(text={}, linkedin=link) == ""
    assert "Hello" in section(text={"motorsport": ["Hello"]}, linkedin="")
    assert "LinkedIn" not in section(text={"motorsport": ["Hello"]}, linkedin="")
    html = section(text={"motorsport": ["Cars & data"]}, linkedin=link)
    assert "Cars &amp; data" in html and f'href="{link}"' in html


def test_every_page_says_how_to_get_in_touch(tmp_path):
    link = json.loads((ROOT / "scripts" / "templates" / "about.json").read_text(encoding="utf-8"))["linkedin"]
    for page in [*build(tmp_path), *(p for p in DOCS.glob("*/index.html") if p.parent.name not in BUILT)]:
        footer = page.read_text(encoding="utf-8").partition("<footer>")[2]
        assert f'href="{link}"' in footer, page


def test_the_saved_race_has_everything_the_pages_ask_for():
    """The interactive pages use these files while OpenF1 is closed."""
    def table(name):
        data = json.loads((DOCS / "assets" / "saved" / f"{name}.json").read_text(encoding="utf-8"))
        assert data["rows"] and all(len(row) == len(data["fields"]) for row in data["rows"]), name
        return [dict(zip(data["fields"], row)) for row in data["rows"]]

    race = table("sessions")[0]["session_key"]
    for endpoint in ("laps", "stints", "drivers", "pit", "race_control", "car_data"):
        table(f"{endpoint}-{race}")
    first = re.search(r"FIRST = \[(\d+)\]", (DOCS / "lap-comparison" / "lap-comparison.js").read_text(encoding="utf-8"))[1]
    for endpoint in ("laps", "drivers", "session_result", "car_data", "location"):
        assert len({row["driver_number"] for row in table(f"{endpoint}-{first}")}) == 2


def test_the_lists_link_every_interactive_page(tmp_path):
    tools = json.loads((ROOT / "scripts" / "templates" / "tools.json").read_text(encoding="utf-8"))
    build(tmp_path)
    linked = [link for page in ("index.html", "security/index.html") for link in re.findall(
        r"class=\"try\" href=\"\.\.?/([^\"]+)/\"", (tmp_path / page).read_text(encoding="utf-8").partition('id="projects"')[2])]
    assert sorted(linked) == sorted(tools)


def test_every_page_leads_back_to_the_list_of_projects(tmp_path):
    pages = [*build(tmp_path), *(p for p in DOCS.glob("*/index.html") if p.parent.name not in BUILT)]
    for page in pages:
        html = page.read_text(encoding="utf-8")
        listed = "security/#projects" if side_of(html) == "security" else "#projects"
        assert re.search(rf'<nav aria-label="Main"><a href="[./]*{listed}"', html), page
        if page.parent.name not in BUILT and page.parent != tmp_path:
            assert re.search(rf'<p class="crumb"><a href="[./]*{listed}">All projects</a>', html), page


def test_every_interactive_page_says_how_to_use_it():
    tools = json.loads((ROOT / "scripts" / "templates" / "tools.json").read_text(encoding="utf-8"))
    sides = [load_projects(side) for side in SIDES]
    for page in DOCS.glob("*/index.html"):
        if page.parent.name not in BUILT:  # built, and not a project
            html = page.read_text(encoding="utf-8")
            assert 'class="how"' in html and f'href="../projects/{tools[page.parent.name]["project"]}/' in html, page
            slug = tools[page.parent.name]["project"]
            projects = next(side for side in sides if any(p["slug"] == slug for p in side))
            assert html == tool_page(html, page.parent.name, projects), f"{page}: run scripts/build_site.py and commit it"


def test_project_pages_start_plainly_and_fold_the_details(tmp_path):
    build(tmp_path)
    for project in both_sides():
        html = (tmp_path / "projects" / project["slug"] / "index.html").read_text(encoding="utf-8")
        article = html.partition('<article class="panel">')[2].partition("</article>")[0]
        assert article.strip().startswith('<div class="opening"><p class="plain">'), project["title"]
        assert article.count("<details") == article.count("</details>")


def test_phone_charts_have_a_wide_one():
    for phone in (DOCS / "assets" / "phone").glob("*.png"):
        assert (DOCS / "assets" / phone.name).exists(), phone


def test_every_page_can_switch_portfolio(tmp_path):
    pages = [*build(tmp_path), *(p for p in DOCS.glob("*/index.html") if p.parent.name not in BUILT)]
    for page in pages:
        html = page.read_text(encoding="utf-8")
        switch = html.partition('class="sides"')[2].partition("</nav>")[0]
        (href, words), = re.findall(r'<a href="([^"]+)">([^<]+)</a>', switch)  # the other side has no aria-current
        home = tmp_path.resolve() if tmp_path in page.parents else DOCS.resolve()
        expected = ("Motorsport", home) if side_of(html) == "security" else ("Cyber security", home / "security")
        assert (words, (page.parent / href).resolve()) == expected, page


def test_both_sides_say_what_is_being_worked_on(tmp_path):
    build(tmp_path)
    work = json.loads((ROOT / "scripts" / "templates" / "working-on.json").read_text(encoding="utf-8"))
    for side, page in (("motorsport", "index.html"), ("security", "security/index.html")):
        html = unescape((tmp_path / page).read_text(encoding="utf-8"))
        section = html.partition('id="working-on"')[2].partition("</section>")[0]
        assert work[side]
        for entry in work[side]:
            assert all(entry[key] in section for key in ("title", "now", "goal"))
            assert ("Coming soon" if entry.get("soon") else entry["stage"]) in section


def test_security_projects_stay_on_their_own_side():
    """A made-up project, because this must hold before the first real one and after it."""
    folder = ROOT / "projects" / "01-results-database"
    project = {"title": "Example & co", "order": 1, "question": "Is it safe?", "status": "First results", "side": "security",
               "finding": "Yes.",
               "plain": "An example.", "demo": "example/", "folder": folder, "slug": "example"}
    html = project_page([project], 0)
    assert 'class="brand" href="../../security/"' in html and 'href="../../security/#projects">All projects' in html
    assert side_of(html) == "security" and "openf1.org\">OpenF1</a>. This" not in html
    assert not {p["slug"] for p in load_projects()} & {p["slug"] for p in load_projects("security")}


def test_no_page_may_run_code_written_into_it(tmp_path):
    for page in [*build(tmp_path), tmp_path / "404.html", *(p for p in DOCS.glob("*/index.html") if p.parent.name not in BUILT)]:
        html = page.read_text(encoding="utf-8")
        policy = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', html)[1]
        rules = {name: sources for name, *sources in (rule.split() for rule in policy.split(";"))}
        assert rules["default-src"] == ["'self'"], page
        assert rules.get("script-src", ["'self'"]) == ["'self'"], page
        assert set(rules.get("connect-src", [])) <= {"'none'", "'self'", "https://api.openf1.org"}, page
        assert rules["object-src"] == rules["base-uri"] == rules["form-action"] == ["'none'"], page
        assert html.index("Content-Security-Policy") < html.index("<script"), page
        assert not re.search(r"<[a-z][^>]*\son[a-z]+=", html), f"{page}: add event handlers from a script file"
        for attributes in re.findall(r"<script\b([^>]*)>", html):
            assert "src=" in attributes or 'type="application/json"' in attributes, f"{page}: move this script to a file"


@pytest.mark.parametrize("attack", [
    "<script>x</script>", "<svg onload=x>", "<img src=x onerror=x>", "<iframe src=x></iframe>", '<p style="color:red">x</p>',
    "[a](javascript:x)", "[a](data:text/html,x)", '<a href="java&#10;script:x">a</a>', "![a](https://evil.test/x.png)",
])
def test_a_readme_cannot_put_code_on_a_page(tmp_path, attack):
    folder = tmp_path / "99-example"
    folder.mkdir()
    (folder / "README.md").write_text(f"# Title\n\n{attack}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="may not use"):
        render_readme(folder)


def test_publishing_installs_only_checked_files():
    """Anything installed before the build could change every page."""
    workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert not re.search(r"run: [^\"'|\n]*: ", workflow), "a command containing a colon and a space needs quotes"
    assert re.findall(r'pip install ([^"\n]+)', workflow) == ["--require-hashes --only-binary :all: -r requirements-site.txt"]
    assert "cache:" not in workflow
    for action in re.findall(r"uses: (\S+)", workflow):
        assert re.fullmatch(r"[\w/-]+@[0-9a-f]{40}", action), action


def test_the_homepage_circuit_is_interlagos():
    track = json.loads((ROOT / "scripts/templates/interlagos.json").read_text(encoding="utf-8"))
    middle, n = track["middle"], len(track["middle"])
    steps = [math.dist(middle[i - 1], middle[i]) for i in range(n)]
    assert abs(sum(steps) - 4309) < 4309 * 0.005  # the official length
    assert sum(middle[i - 1][0] * middle[i][1] - middle[i][0] * middle[i - 1][1] for i in range(n)) > 0  # anticlockwise
    assert len(track["turns"]) == 15 and [t["at"] for t in track["turns"]] == sorted(t["at"] for t in track["turns"])
    assert track["match"]["apart"] < track["match"]["width"] / 2  # car positions, from another source, fall on it
    for x, y, *_ in track["lap"]:  # the car never leaves the track
        near = min(range(n), key=lambda i: math.dist(middle[i], (x, y)))
        assert math.dist(middle[near], (x, y)) < max(math.dist(middle[near], track[side][near]) for side in ("left", "right")) + 3
    assert abs((len(track["lap"]) - 1) * track["every"] - track["time"]) < track["every"]


def test_the_two_grounds_and_their_contrast(tmp_path):
    """Pages to read are light; tools and the cyber security front page are dark. Text passes WCAG AA on both."""
    css = (DOCS / "assets/site.css").read_text(encoding="utf-8")

    def light(colour):
        parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        return sum(k * (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4) for k, c in zip((0.2126, 0.7152, 0.0722), parts))

    def contrast(a, b):
        high, low = sorted((light(a), light(b)), reverse=True)
        return (high + 0.05) / (low + 0.05)

    for ground in (r":root,\.dark", r"\.paper"):
        block = re.search(ground + r"\{(color-scheme.*?)\}", css, re.S)[1]
        colour = dict(re.findall(r"--([\w-]+):(#[0-9a-f]{6})", block))
        for text in ("ink", "muted", "action"):
            for behind in ("bg", "surface"):
                assert contrast(colour[text], colour[behind]) >= 4.5, (ground, text, behind)
    assert contrast(re.search(r"--mark:(#[0-9a-f]{6})", css)[1], "#ffffff") >= 4.5
    build(tmp_path)
    ground = {p: re.search(r'<body class="([^"]*)"', (tmp_path / p / "index.html").read_text(encoding="utf-8"))[1]
              for p in ("", "security", "projects/comparing-laps", "projects/honeypot")}
    assert ground == {"": "paper", "security": "cyber", "projects/comparing-laps": "paper", "projects/honeypot": "paper cyber"}


def test_the_timing_colours_the_tools_use_are_styled():
    css = (DOCS / "assets/site.css").read_text(encoding="utf-8")
    for name in ("fastest", "time-lost", "time-gained"):
        assert re.search(rf"^\.{name}\{{color:", css, re.M), name
        assert any(name in path.read_text(encoding="utf-8") for path in DOCS.glob("*/*.js")), name


def test_every_corner_of_the_homepage_leads_somewhere(tmp_path):
    build(tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    work = json.loads((ROOT / "scripts/templates/working-on.json").read_text(encoding="utf-8"))["motorsport"]
    corners = re.findall(r'<a href="([^"]+)" tabindex="-1"', html)
    assert corners == [f"./projects/{p['slug']}/" for p in load_projects()] + [f"#work-{i}" for i in range(1, len(work) + 1)][:15 - len(load_projects())]
    assert corners == re.findall(r'<li[^>]*><(?:h3|p)><a href="([^"]+)"', html)
    assert all(f'<details id="{c[1:]}">' in html for c in corners if c.startswith("#"))


def test_every_project_has_a_card_on_its_homepage(tmp_path):
    build(tmp_path)
    for side, page in (("motorsport", "index.html"), ("security", "security/index.html")):
        html = unescape((tmp_path / page).read_text(encoding="utf-8"))
        for project in load_projects(side):
            assert len(project["card"]) <= 150, f"{project['title']}: {len(project['card'])} characters"
            assert f">{project['card']}</p>" in html, project["title"]


def test_project_pages_go_from_plain_to_technical_and_name_their_sources(tmp_path):
    build(tmp_path)
    shapes = set()
    for project in both_sides():
        html = (tmp_path / "projects" / project["slug"] / "index.html").read_text(encoding="utf-8")
        article = html.partition('<article class="panel">')[2].partition("</article>")[0]
        assert article.strip().startswith('<div class="opening"><p class="plain">') and article.count("</p>", 0, article.index("</div>")) == 2, project["title"]
        assert unescape(html.partition('class="lead">')[2].partition("</p>")[0]) == project.get("opening", project["question"])
        sections = re.findall(r'(<details class="part"><summary>)?<h2 id="([^"]+)">(.+?)</h2>', article)
        opened = [unescape(name) for folded, _, name in sections if not folded]
        assert project.get("first") in (None, "picture", opened[0]), project["title"]
        assert {*project["open"], "Limits", "Sources"} <= set(opened), project["title"]
        assert len(opened) < len(sections), f"{project['title']} folds nothing, so it is long on a phone"
        assert ("<img" in article.partition("<h2")[0]) == (project.get("first") == "picture"), project["title"]
        assert "https://" in article[article.index('id="sources"'):], f"{project['title']} needs a source with a link"
        listed = re.findall(r'<li><a href="#([^"]+)"', html.partition('class="contents"')[2].partition("</details>")[0])
        assert listed == [id_ for _, id_, _ in sections], project["title"]
        shapes.add((project.get("first") in (None, "picture") and project.get("first"), "opening" in project))
    assert len(shapes) > 3  # the pages are not all built the same way


def test_the_site_gives_no_private_contact_details(tmp_path):
    for page in build(tmp_path):
        words = re.sub(r"<script.*?</script>|<[^>]+>", " ", page.read_text(encoding="utf-8"), flags=re.S)
        assert not re.search(r"[\w.]+@(gmail|outlook|hotmail|icloud|yahoo)\.|(?<![\d.])(?:\+61|0)4\d{2}[ -]?\d{3}[ -]?\d{3}(?!\d)", words), page


def test_the_drawing_of_the_car_matches_the_fitted_car():
    import model_car

    assert (DOCS / "assets" / "model-car.svg").read_text(encoding="utf-8") == model_car.wide()
    assert (DOCS / "assets" / "phone" / "model-car.svg").read_text(encoding="utf-8") == model_car.narrow()


def test_every_page_with_a_slider_loads_the_script_that_draws_it():
    pages = [page for page in DOCS.glob("*/index.html") if 'type="range"' in page.read_text(encoding="utf-8")]
    assert pages
    for page in pages:
        assert "assets/site.js" in page.read_text(encoding="utf-8"), f"{page}: its sliders would be plain"


def test_a_slider_moved_onto_a_chart_gives_up_its_blocks():
    move = (DOCS / "assets" / "scope.js").read_text(encoding="utf-8")
    assert "range.classList.remove('lights')" in move, "the blocks of site.js would cover the trace under the slider"
