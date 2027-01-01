# Motorsport data science

A portfolio of motorsport data projects by Wyllie Blair: race strategy, car performance and the data engineering behind them.

**[See the portfolio site](https://wyllieblair.github.io/motorsport-data-science/)**, with several projects you can try in the browser. The strongest projects come first below.

| Project | Question |
|---|---|
| [Race strategy control room](projects/23-control-room) | Could you have run the race better than the team did? |
| [AI that plays out a race](projects/33-race-transformer) | Can an AI learn how a race unfolds from lap times alone? |
| [Driver versus car performance](projects/05-driver-vs-car) | How much of a result is the driver, and how much is the car? |
| [Pit stop prediction with machine learning](projects/20-pit-stop-prediction) | Can machine learning see a rival's pit stop coming? |
| [Race engineer](projects/38-race-engineer) | What would you change on the car to make it quicker? |
| [What makes a lap fast](projects/09-what-makes-a-lap-fast) | What holds a Formula 1 car back on a lap, and where is there time to find? |
| [Aero and set-up model](projects/34-aero-setup-model) | Can a model predict what the air will do to a wing or a car it has never seen? |
| [Sideslip estimator](projects/36-sideslip-estimator) | Can a car's ordinary sensors show how far it is sliding? |
| [Tyres and race pace](projects/04-tyres-and-race-pace) | How fast do tyres degrade, and who was really quickest once that is taken out? |
| [Comparing laps](projects/21-comparing-laps) | Where does one lap beat another, and does it happen again? |
| [My own driving](projects/18-my-own-driving) | Where do I lose time on a lap, and what is the car doing there? |
| [Sensor anomaly detection](projects/11-sensor-anomaly-detection) | How quickly can a failing sensor be caught without false alarms? |
| [Failing parts from vibration](projects/37-failing-parts) | Can a neural network tell that a part is about to fail better than a simple limit can? |
| [Motorsport results database](projects/01-results-database) | Can one tested SQL database answer questions across every F1 season? |
| [Supercars parity](projects/15-supercars-parity) | Is Ford against Holden and Chevrolet a fair fight in Supercars? |

### Cyber security

These are on the site's cyber security side.

| Project | Question |
|---|---|
| [Car network attack detector](projects/24-car-network-attacks) | Can a car tell when someone is faking its messages? |
| [Security test of this website](projects/25-site-security) | Could someone attack this website? |
| [Security operations centre](projects/26-operations-centre) | Could you spot a break-in among the false alarms, and stop it in time? |
| [Honeypot](projects/27-honeypot) | Can a decoy computer record what attackers do without becoming a way in? |
| [Attack labs](projects/28-attack-labs) | How far can an attacker get on small, ordinary mistakes, and what stops them? |
| [The Larkspur job](projects/29-larkspur-ctf) | Can you break into a vault that was built to be broken into? |
| [Phishing detector](projects/31-phishing-detector) | Can a model spot phishing it has never seen, and say why? |
| [Which vulnerabilities to fix first](projects/32-vulnerability-priority) | With tens of thousands of security holes waiting, which should be fixed first? |

### Earlier work

These are no longer on the site. Their code and results are still here, and other projects use some of them.

| Project | Question |
|---|---|
| [Safety car probability model](projects/08-safety-car-probability) | How likely is a safety car on any given lap at each circuit? |
| [Trackside computer vision](projects/13-trackside-vision) | Can gaps and racing lines be measured from video? |
| [Bathurst 1000 starting place](projects/16-bathurst-grid) | How much does the starting place matter in the Bathurst 1000? |
| [Supercars driver ratings](projects/17-supercars-driver-ratings) | Who are the best Supercars drivers once the car is taken out? |

Every project has a folder in `projects/`. Its README says whether there are results yet. Six projects bring together work that began as separate ones. In those, each part has its own folder inside, with its code, results and full notes.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

Each project's README explains how to reproduce its results. Data is downloaded on first use and kept in `data/`. Code shared between projects is in `src/racelab/`.

OpenF1's data is licensed CC BY-NC-SA 4.0, for non-commercial use. One race and two qualifying laps from it are kept in `docs/assets/saved/`, under the same licence, so the interactive pages still work while OpenF1 is closed. `scripts/fetch_saved_race.py` makes them. The lap on the homepage, in `scripts/templates/interlagos.json`, is under that licence too. The track widths and lines in the project on what makes a lap fast, and the homepage's track, come from the TUM racetrack database. The shapes of five Australian circuits are © OpenStreetMap contributors, under the ODbL.

## Update the portfolio site

Each project's page is made from its own folder, so projects can be worked on separately:

- `project.json` describes the project: `title`, `order`, `stage`, `question` and `status` (`Planned`, `In progress` or `First results`). `stage` is the part of a race weekend it belongs to: `Setting up the car`, `Qualifying`, `The race` or `After the flag`.
- Once there is a result, add `finding` (a sentence or two, shown when the page is shared). Add `image` (a file in `docs/`), `alt` (its description) and, if there is an interactive page in `docs/`, `demo`.
- `order` is the project's place within its stage, strongest first.
- `side` set to `security` puts a project on the cyber security side. It then needs no `stage`, and `order` is its place in that side's list.
- `replaces` keeps old links working when projects are combined. It lists each old page's name with the section of this page that took its place, and the build puts a redirect at the old address.
- `archived` set to `true` takes a project off the site and keeps its folder. Links to it then go to GitHub.
- `card` is one or two sentences, up to about 150 characters, on what the project is. It is the summary on the homepages.
- `plain` is two to four sentences in everyday words, for someone who knows neither racing nor data science. It opens the project's page beside the README's answer, so say what the project does and leave the result to the answer. End the README with a short `## Sources` list.
- `opening` is a finding or a scene to show under the title in place of the question. Start the README with the same line, and its answer with `**In short:**`.
- `first` is what the page shows first, so that each project leads with what it does best: `picture` for its main picture, or the name of a section. Without it, the page goes on to the README's first section, which says why the project matters.
- `open` names the sections left open. The others fold under their headings, which keeps pages short on a phone. Every page ends with `Limits` beside `Next steps` and `Sources`. `Reproduce it` stays in the README.
- `terms` lists words to explain at the top of the project's page. Their meanings are in `scripts/templates/glossary.json`.
- `README.md` becomes the project's page. Start it with the title, a `**Question:**` line and an `**Answer:**` line, then use `##` sections. The first says why the project matters. Say how it was built and what went wrong, using only problems that really happened, under whatever headings fit the project. Every page has `Limits`. Relative links and images are adjusted for the site.

The site is laid out like a forum: projects are grouped into boards, and each project page reads like a tutorial with the rest of its board beside it. The motorsport side has a short homepage and one page listing every project, `/projects/`. The cyber security side does both on `/security/`. Each homepage has a decision for the visitor to make. Its numbers come from a real run of the control room or the operations centre, and are written by hand in `home.html` and `security.html`, so check them again if either model changes.

The About me section on the homepage comes from `scripts/templates/about.json`: `intro` is the line under the heading of each homepage, `text` the paragraphs and `qualifications` the list for each side, so that the two don't repeat each other, and `linkedin` a profile address. Keep phone numbers, email addresses and the names of other people out of it. The LinkedIn link appears once the address is filled in.

The Working on sections, one for each side of the site, come from `scripts/templates/working-on.json`. Each entry has a `title`, what it is `about`, its `stage` (`Idea`, `Planned`, `Building`, `Testing` or `Finished`), what is happening `now`, its end `goal` and, if it continues a project, that `project`'s folder. Add `"soon": true` to say "Coming soon" in place of the stage.

Images go in `docs/assets/`. Phones get a narrow copy from `docs/assets/phone/` if there is one with the same name. After a result changes, run `python scripts/phone_charts.py` to draw the copies again. Add `--download` for the two that need race data. The copies of the four interactive pages are screenshots. To build and view the site:

```bash
pip install -r requirements-site.txt
python scripts/build_site.py
python -m http.server -d docs
```

The site is published with only the packages in `requirements-site.txt`, and each file must match its hash there. Keep scripts in their own files, because the pages block code written into them. A README may not contain scripts or pictures from other sites, and the build stops if one does.

Each interactive page has its own folder in `docs/`. When you add one, describe how to use it in `scripts/templates/tools.json`, and say in `why` what it matters for. A second page for the same project also needs a `name` there. `section` is the part of the project's page that explains the tool. `build_site.py` writes the header, the link back to the list and those instructions into every interactive page, between the `header`, `crumb` and `help` comments. A page that has to load its data also needs `waiting`, which draws grey blocks in place of its parts until they arrive: one list for each row, holding each block's share of the width and its height in pixels. Commit the pages it changes.

The links at the top right switch between motorsport and cyber security. The marker under the chosen side slides across, using the browser's own page transitions, so no script is needed. Both homepages are made from `scripts/templates/home.html`.

The built pages (`docs/index.html`, `docs/projects/` and `docs/security/`) are not committed. The layout is in `scripts/templates/` and the styles are in `docs/assets/site.css`. The look is brutalist: slabs of concrete grey stacked with gaps, wide heavy type, and no lines, rounded corners or shadows. Pages to read are light. Tools and the cyber security homepage are dark. Any block can switch with the class `paper` or `dark`. Headings use Archivo, cut to its widest, and everything else uses Plus Jakarta Sans, with figures of one width so that they line up. Those are the only two typefaces. A picture's title in a README, in quotes after its address, becomes the line under the chart that says how to read it. Movement is in `docs/assets/site.js`, `site.css`, `sides.js` (sliding between the two homepages) and `motion.js` (the interactive pages), and it all stops for visitors who ask their device for less. `scope.js` draws the speed, throttle and brake traces that follow the car on three of those pages. Parts of a page move as they are scrolled to, so what moves is always on the screen.

Blue marks what is chosen now and what can be pressed. Every other colour is kept for data, and each one means the same thing on every page. The names are at the top of `site.css`:

| Name | Meaning |
|---|---|
| `--mark` and `--action` (blue) | Something you can use, or have selected |
| `--quickest` (purple) | Quickest of all |
| `--gain` (green) | Time gained, or a personal best |
| `--loss` (red) | Time lost, or a fault |
| `--cmp` (orange) | The second car or lap in a comparison |
| `--soft`, `--medium`, `--hard` | Tyre types |

The motorsport homepage is a map of Interlagos with a project at each corner, then the work under way if any of the 15 corners are left. All work under way is also in its own section below. A project lights up when the car is within 1.3 seconds of its corner, or when a visitor points at it. The track and its edges come from the TUM racetrack database. The car on it and a check on the shape come from OpenF1 car positions. `scripts/home_circuit.mjs` measures all of it and prints how well the two sources agree, and `scripts/home_screen.py` draws it. The cyber security homepage is laid out like a network capture. It goes through its projects by itself until a visitor chooses one, and the rack beside the title slides out the matching slab. The rack comes from `home_screen.py`, and it was inspired by [hairline](https://github.com/lucasmarkes/hairline). A README can also show an SVG line drawing, which the page draws stroke by stroke. `scripts/model_car.py` makes the one of the car from saved results, in the manner of [dimensional-drawing](https://github.com/enesozturk/dimensional-drawing). On the cyber security side, each project needs a `kind` in its `project.json` for the Type column. The car has no pause button, which Wyllie asked for. It stays still for visitors who ask their device for less motion.

Every slider looks like the shift lights on a steering wheel: blocks that climb and light up. `site.js` adds them to any `<input type="range">`, so a page needs nothing extra. Sliders laid over a chart, inside `.trace` or `.scope-strip`, are left alone.

Charts take their colours and typeface from `src/racelab/charts.py`: blue for what the chart is about, near black for what it is compared with, and grey for anything else. After changing it, run `python scripts/phone_charts.py --wide` and then again without `--wide`. Text on the site comes in six sizes, `--t1` to `--t6` in `site.css`. Pictures of the interactive pages are screenshots, so take them again when the look changes.

## Licence

The code is under the [MIT licence](LICENSE), so you can reuse it if you keep the copyright notice. The licence doesn't cover the data, footage, track shapes or font, or files made from them, such as those in `results/` and the circuit files in `docs/`. Those keep their sources' terms, and some don't allow commercial use.

## Credits

Timing data comes through [OpenF1](https://openf1.org), and historical results from [Jolpica F1](https://github.com/jolpica/jolpica-f1) (CC BY-NC-SA 4.0). Supercars results come from [Wikipedia](https://en.wikipedia.org/wiki/Supercars_Championship) (CC BY-SA 4.0). The circuit outline on the site is drawn from the [TUM racetrack database](https://github.com/TUMFTM/racetrack-database) (LGPL-3.0). Trackside footage is from the [RACECAR dataset](https://github.com/linklab-uva/RACECAR_DATA) (CC BY-NC 4.0). Wing airflow simulations are from [groundeffect-ml](https://github.com/danielbruno77/groundeffect-ml) (MIT licence), and car ones from [DrivAerML](https://huggingface.co/datasets/neashton/drivaerml) (CC BY-SA 4.0, which also covers `docs/aero-setup/car.json`). Car network traffic is from the [ROAD](https://zenodo.org/records/10462796) and [CAN-MIRGU](https://archive.ics.uci.edu/dataset/1035/can-mirgu) datasets (both CC BY 4.0). Vulnerability records come from the [CVE Program](https://www.cve.org) ([terms](https://www.cve.org/Legal/TermsOfUse)), © The MITRE Corporation, and the exploited list from [CISA](https://github.com/cisagov/kev-data) (CC0). Past attack predictions are [EPSS](https://www.first.org/epss) scores from FIRST. The 3D Interlagos in `docs/race-engineer/` uses buildings and a lake from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), so `land.json` is under the ODbL. Its land heights are produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. Its road, kerbs and trees come from the 2017 [laser survey](https://registry.opendata.aws/pmsp-lidar/) by Prefeitura de São Paulo, GeoSampa, so `survey.json` is under the GPL 3. It is drawn with [three.js](https://threejs.org) ([MIT licence](docs/assets/three/LICENSE)). Bearing vibration comes from [Raszka and Grycz](https://zenodo.org/records/25391974) and [Paderborn University](https://zenodo.org/records/10868257) (both CC BY 4.0, which also covers the sounds in `docs/bearing-alarm/`). The phishing detector learned from the [Phishing Email Curated Datasets](https://zenodo.org/records/8339691) (CC BY 4.0). This is an independent student project, not associated with Formula 1, Supercars or any team.

The fonts are Plus Jakarta Sans (also in `src/racelab/fonts/`, for charts, [licence](docs/assets/plus-jakarta-sans-license.txt), with its narrow word space widened) and Archivo ([licence](docs/assets/archivo-license.txt)), both under the SIL Open Font License.
