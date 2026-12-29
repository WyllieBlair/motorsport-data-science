# Motorsport data science

A portfolio of motorsport data projects by Wyllie Blair: race strategy, car performance and the data engineering behind them.

<!-- projects:start -->
| Project | Question | Status |
|---|---|---|
| [Race strategy simulator](projects/07-strategy-simulator) | Which pit strategy gives the best range of finishing positions across thousands of simulated races? | First results |
| [Tyre degradation model](projects/04-tyre-degradation) | How much time does each tyre compound lose per lap, once fuel burn is separated out? | First results |
| Endurance strategy under uncertainty | How should an IMSA or WEC team plan fuel, tyres and driver stints around cautions? | Planned |
| Motorsport results database | Can one tested SQL database answer questions across every F1 season? | Planned |
| Race pace report | Who was really quickest once pit laps, safety cars and outliers are removed? | Planned |
| Qualifying telemetry comparison | Where on the lap does one driver gain time on another? | Planned |
| Driver versus car performance | How much of a result is the driver, and how much is the car? | Planned |
| Pit stop and undercut analysis | When does an undercut work, and what is it worth? | Planned |
| Safety car probability model | How likely is a safety car on any given lap at each circuit? | Planned |
| Lap time simulation | How do grip, drag, downforce, mass and power change lap time by circuit? | Planned |
| Racing line optimisation | How do the shortest, smoothest and fastest lines differ? | Planned |
| Sensor anomaly detection | How quickly can a failing sensor be caught without false alarms? | Planned |
| Trackside computer vision | Can gaps and racing lines be measured from video? | Planned |
| Live pit wall dashboard | What would a strategist need to see, lap by lap, in a replayed race? | Planned |
<!-- projects:end -->

Each project gets a folder in `projects/` when work on it starts.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

Each project's README explains how to reproduce its results. Data is downloaded on first use and kept in `data/`. Code shared between projects is in `src/racelab/`.

## Update the portfolio site

The site is `docs/index.html`, made for GitHub Pages. Edit `scripts/projects.json`, then rebuild the page and the table above:

```bash
python scripts/build_site.py
```

## Credits

Timing data comes through [OpenF1](https://openf1.org). The circuit outline on the site is drawn from the [TUM racetrack database](https://github.com/TUMFTM/racetrack-database) (LGPL-3.0). This is an independent student project, not associated with Formula 1 or any team.
