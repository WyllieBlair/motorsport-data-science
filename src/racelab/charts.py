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
    "font.family": ["Geist", "DejaVu Sans"], "text.color": INK, "axes.labelcolor": INK, "axes.edgecolor": MUTED,
    "xtick.color": INK, "ytick.color": INK, "axes.facecolor": PAPER, "figure.facecolor": PAPER, "savefig.facecolor": PAPER,
    "legend.facecolor": PAPER, "grid.color": GRID, "axes.titleweight": "bold",
})


def shades(*colours: str) -> LinearSegmentedColormap:
    """A colour scale through the colours given."""
    return LinearSegmentedColormap.from_list("site", colours)
