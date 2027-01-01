"""The look of every chart: the website's own type and colours, so a chart sits on a page as part of it.

Importing this sets matplotlib up. Blue marks what a chart is about, ink is what it is compared with,
and grey is a third thing. Text on blue or ink is WHITE.
"""

from pathlib import Path

import matplotlib
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap

INK, MUTED = "#121414", "#414543"  # text, and quieter text
BLUE, DARK, GREY = "#3d4dff", "#2b3030", "#858b86"  # series, in the order above
PAPER, PALE, GRID = "#d9dbd7", "#c2c5c0", "#b9bcb7"  # the page, an empty area on it, and lines behind the data
WHITE = "#ffffff"

for font in (Path(__file__).parent / "fonts").glob("*.ttf"):
    font_manager.fontManager.addfont(font)
matplotlib.rcParams.update({
    "font.family": ["Plus Jakarta Sans", "DejaVu Sans"], "text.color": INK, "axes.labelcolor": INK, "axes.edgecolor": MUTED,
    "xtick.color": INK, "ytick.color": INK, "axes.facecolor": PAPER, "figure.facecolor": PAPER, "savefig.facecolor": PAPER,
    "legend.facecolor": PAPER, "grid.color": GRID, "axes.titleweight": "bold",
})


# Timing data names a driver by three letters. A chart gives the surname, which more people know.
SURNAMES = {
    "ALB": "Albon", "ALO": "Alonso", "ANT": "Antonelli", "BEA": "Bearman", "BOR": "Bortoleto", "BOT": "Bottas",
    "CAM": "Camara", "COL": "Colapinto", "DEV": "De Vries", "DOO": "Doohan", "GAS": "Gasly", "HAD": "Hadjar",
    "HAM": "Hamilton", "HIR": "Hirakawa", "HUL": "Hülkenberg", "LAW": "Lawson", "LEC": "Leclerc", "LIN": "Lindblad",
    "MAG": "Magnussen", "NOR": "Norris", "OCO": "Ocon", "PER": "Pérez", "PIA": "Piastri", "RIC": "Ricciardo",
    "RUS": "Russell", "SAI": "Sainz", "SAR": "Sargeant", "STR": "Stroll", "TSU": "Tsunoda", "VER": "Verstappen",
    "ZHO": "Zhou",
}


def surname(code: str) -> str:
    return SURNAMES.get(code, code)


def shades(*colours: str) -> LinearSegmentedColormap:
    """A colour scale through the colours given."""
    return LinearSegmentedColormap.from_list("site", colours)
