"""Draw a narrow copy of each chart for phones, with the same code and saved results as the wide one.

With --wide it redraws the wide charts instead, which is quicker than running every project after a
change to their look (src/racelab/charts.py). Run it after any project's results change. The copies go to docs/assets/phone/, and
build_site.py shows them on small screens. Charts that need more than the saved
results are only drawn with --download, and my own laps with --laps, which asks Garage 61 for them.

Usage: python scripts/phone_charts.py [--download] [--laps] [--wide]
"""

import argparse
import importlib.util
import re
import sys
import textwrap
from functools import partial
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = ROOT / "projects"
PHONE = ROOT / "docs" / "assets" / "phone"
WIDTH = 4.0  # inches, so 10 point text is easy to read on a phone about 330 pixels wide
LETTERS = 46  # that fit across the drawing


def wrap(text: str, letters: int = LETTERS) -> str:
    return "\n".join(textwrap.fill(line, letters) for line in text.split("\n"))


def go_narrow() -> None:
    """Make every chart drawn from here on narrow: panels stacked, one legend entry a line, long labels wrapped."""
    figure, subplots, save, legend, axes_legend = plt.figure, plt.subplots, Figure.savefig, Figure.legend, Axes.legend

    def narrow_figure(*args, figsize=(8, 5), **kwargs):
        return figure(*args, figsize=(WIDTH, max(figsize[1], 3.6)), **kwargs)

    def narrow_subplots(rows=1, columns=1, figsize=(8, 5), **kwargs):
        if columns > 1:
            figsize = (WIDTH, figsize[1] * columns * (0.8 if rows == 1 else 1))
            rows, columns = rows * columns, 1
            kwargs.pop("width_ratios", None)
        return subplots(rows, columns, figsize=figsize, **kwargs)

    def narrow_save(self, path, **kwargs):
        for ax in self.axes:
            for axis in (ax.xaxis, ax.yaxis):
                axis.label.set_text(wrap(axis.label.get_text(), LETTERS if axis is ax.xaxis else 40))
            ax.xaxis.label.set(ha="right", x=1)  # leaves room for long labels beside a narrow chart
            for title in (ax.title, ax._left_title):
                title.set_text(wrap(title.get_text(), 22 if len(self.axes) > 1 else 40))
            for text in ax.texts:
                if text.get_text()[:1] == "◀" or text.get_text()[-1:] == "▶":  # two notes that share a line
                    text.set(text=wrap(text.get_text(), 17), fontsize=9)
        for title in (self._suptitle, self._supxlabel):
            if title:
                title.set_text(wrap(title.get_text()))
        PHONE.mkdir(exist_ok=True)
        save(self, PHONE / Path(path).name, dpi=220, facecolor=self.get_facecolor(), pil_kwargs={"optimize": True})
        print(Path(path).name)

    def narrow_legend(self, *args, **kwargs):
        return legend(self, *args, **{**kwargs, "ncols": 1})

    def narrow_axes_legend(self, *args, **kwargs):
        if len(self.figure.axes) > 1:
            return axes_legend(self, *args, **{**kwargs, "ncols": 1})
        kwargs.pop("bbox_to_anchor", None)
        return narrow_legend(self.figure, *args, **{**kwargs, "loc": "outside upper left"})

    plt.figure, plt.subplots, Figure.savefig = narrow_figure, narrow_subplots, narrow_save
    Figure.legend, Axes.legend = narrow_legend, narrow_axes_legend


def project(folder: str, script: str = "run.py"):
    """A project's script as a module, and a reader for its saved results."""
    path = PROJECTS / folder / script
    sys.path.insert(0, str(path.parent))
    sys.modules.pop("run", None)  # another project's script of the same name
    spec = importlib.util.spec_from_file_location(f"{script[:-3]}_{re.sub(r'[^a-z0-9]', '_', folder)}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module, lambda name, **kwargs: pd.read_csv(path.parent / "results" / f"{name}.csv", **kwargs)


def from_results(narrow: bool = True) -> None:
    run, read = project("01-results-database")
    run.plot(read("1-titles-changed-by-dropped-scores"), run.SITE_FIGURE)

    run, read = project("04-tyres-and-race-pace/race-pace")
    races = read("races")
    races = races[races["Excluded"].isna()]
    run.plot_overview(races, run.ASSETS / "race-pace.png")
    run.plot_winners(races[races["Year"] == races["Year"].max()], run.ASSETS / "race-pace-latest.png")
    run.plot_seasons(read("season"), run.ASSETS / "race-pace-season.png")

    run, read = project("21-comparing-laps/qualifying")
    shares, sources, strong = read("shares"), read("sources"), read("strengths")
    run.plot_shares(shares[shares["Year"].astype(str) == "All"], run.ASSETS / "qualifying-telemetry-season.png")
    run.plot_habits(sources[sources["Of"] == "Where time is gained"],
                    strong[strong["Holds"]].sort_values("Gain", ascending=False),
                    run.ASSETS / "qualifying-telemetry-habits.png")

    run, read = project("04-tyres-and-race-pace/tyre-wear")
    races = read("races")
    run.plot(read("circuits", index_col="Circuit"), races[races["Excluded"].isna()], run.SITE_FIGURE)
    run.plot_late(read("late-drop"), run.DROP_FIGURE)

    run, read = project("05-driver-vs-car")
    run.plot(read("drivers"), run.SITE_FIGURE)

    run, read = project("23-control-room/undercut")
    known = read("exchanges")
    known["Needed"] = known["GapBefore"] + known["Penalty"] - known["RivalPenalty"]
    model = run.fit_model(known[known["Year"].isin(run.FIT)])
    run.plot_gain(known, model, run.ASSETS / "undercut-gain.png")
    run.plot_success(run.by_gap(known, model), run.ASSETS / "undercut-success.png")

    run, read = project("09-what-makes-a-lap-fast/lap-time-simulation")
    table = read("sensitivity")
    run.plot_wing(table, run.ASSETS / "lap-time-simulation.png")
    run.plot_trace(read("trace"), run.ASSETS / "lap-time-trace.png")
    if narrow:
        run.LABELS = {name: label.replace("downforce", "down-\nforce").replace(" ", "\n") for name, label in run.LABELS.items()}
    run.plot_sensitivity(table, run.ASSETS / "lap-time-sensitivity.png")
    run.plot_grip(read("grip"), run.ASSETS / "lap-time-grip.png")

    run, read = project("09-what-makes-a-lap-fast/racing-line")
    run.plot_losses(read("lines"), run.ASSETS / "racing-line-losses.png")
    cars, read = project("09-what-makes-a-lap-fast/racing-line", "compare_cars.py")
    cars.plot(read("cars"), cars.ASSETS / "racing-line-cars.png")

    run, read = project("11-sensor-anomaly-detection")
    caught = read("detection")
    run.plot(caught[caught["Version"] == run.CHOSEN], run.SITE_FIGURE)

    which, read = project("11-sensor-anomaly-detection", "which_sensor.py")
    named = read("which-sensor")
    which.plot(named[(named["Test"] == "2025 races") & (named["Version"] == "Same false alarms")], which.SITE_FIGURE)

    run, read = project("23-control-room/endurance")
    run.plot(read("plans"), run.SITE_FIGURE)

    run, read = project("15-supercars-parity")
    run.plot(read("seasons"), run.SITE_FIGURE)
    run.plot_grid(read("cars-on-the-grid"), run.GRID_FIGURE)

    run, read = project("09-what-makes-a-lap-fast/car-dynamics")
    circuits = read("circuits", index_col="Circuit")
    run.plot_limits(circuits)
    run.plot_speed(read("forces-by-speed", index_col="Speed"))
    run.plot_wear(circuits.dropna(subset="Wear"))

    run, read = project("33-race-transformer", "charts.py")
    run.main()

    run, read = project("20-pit-stop-prediction")
    scores = read("scores")
    scores = scores[scores["Season"] == "Both"].set_index("Method")
    run.plot_scores(scores, scores["StopRate"].iloc[0])
    run.plot_race(read("race-drawn"), narrow=narrow)

    run, read = project("18-my-own-driving/handling-balance")
    run.plot_corners(read("extra-steering", index_col=["Corner", "Session"]), run.ASSETS / "handling-balance.png")

    run, read = project("32-vulnerability-priority")
    run.plot(read("curve", index_col="Fixes"), int(read("methods")["Exploited"].iloc[0]))

    run, read = project("26-operations-centre", "chart.py")
    run.orders_chart(read("shifts"))
    run.unseen_chart(read("ranking", index_col=0))
    run.real_chart(read("real-alerts"))

    run, read = project("31-phishing-detector")
    run.plot(read("development"), read("test"), run.SITE_FIGURE)

    run, read = project("27-honeypot", "real.py")
    run.plot(read("real-outcomes").to_dict("records"))

    run, read = project("24-car-network-attacks")
    run.chart(read("attacks"), run.ROOT / "docs" / "assets" / "car-network-attacks.png", phone=narrow)

    run, read = project("37-failing-parts")
    run.draw()

    run, read = project("34-aero-setup-model")
    run.draw()

    run, _ = project("36-sideslip-estimator")
    run.charts()


def from_downloads(narrow: bool = True) -> None:
    run, _ = project("21-comparing-laps/qualifying")
    session, rows = run.tm.load_session(2024, "Monza")
    run.plot_example(session, next(r for r in rows if r["Kind"] == "Front two"), "Monza", 2024,
                     run.ASSETS / "qualifying-telemetry.png", narrow=narrow)

    run, read = project("09-what-makes-a-lap-fast/racing-line")
    years = pd.read_csv(run.CAR / "validation.csv", index_col="Circuit")["Year"]
    car = run.Car(**read("car", index_col="Property")["Value"])
    circuit = run.carfit.load("Hungaroring", years["Hungaroring"])
    _, offsets = run.solve(circuit, car)
    run.plot_corner(circuit, offsets, car, run.ASSETS / "racing-line.png", narrow=narrow)


def from_laps(narrow: bool = True) -> None:
    """The charts of my own driving. The lap files stay off this repository, so these start from Garage 61."""
    run, _ = project("18-my-own-driving/driving-style")
    run.plot_causes = partial(run.plot_causes, narrow=narrow)
    sys.argv = ["run.py", "--track", "Dino Ferrari Grand Prix", "--car", "911 Cup (992.2)", "--title", "Porsche 911 Cup at Imola", "--names",
                "Tamburello,Villeneuve,Tosa,Piratella,Acque Minerali,Variante Alta,Rivazza 1,Rivazza 2"]
    run.main()
    run, _ = project("18-my-own-driving/handling-balance")
    sys.argv = ["run.py"]
    run.main()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--download", action="store_true", help="also draw the charts that need data downloaded")
    parser.add_argument("--laps", action="store_true", help="also draw the charts of my own laps, from Garage 61")
    parser.add_argument("--wide", action="store_true", help="redraw the wide charts, not the narrow ones")
    asked = parser.parse_args()
    if not asked.wide:
        go_narrow()
    from_results(narrow=not asked.wide)
    if asked.download:
        from_downloads(narrow=not asked.wide)
    if asked.laps:
        from_laps(narrow=not asked.wide)
