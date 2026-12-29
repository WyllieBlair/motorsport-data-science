"""Separate what a driver does every time from what happened once.

Two teammates are compared several times over a weekend and over many weekends.
What repeats between weekends is a habit. What repeats only within a weekend
belongs to that circuit or car set-up. What never repeats is a mistake, a gust
of wind or a measuring error.
"""

import numpy as np
import pandas as pd
from scipy import stats

DRAWS = 2000
SOURCES = ["Habit", "Weekend", "One-off"]


def profiles(table: pd.DataFrame, zones: list[str]) -> pd.DataFrame:
    """Each comparison seen from one fixed driver of the pair, with the overall pace taken out.

    The result has one column per zone: seconds gained there beyond the usual
    share of the whole gap. Each row adds up to zero.
    """
    gains = table[[f"Gain {z}" for z in zones]].to_numpy()
    total = gains.sum(axis=1)
    usual = gains.sum(axis=0) / total.sum()
    first = table[["Faster", "Slower"]].min(axis=1)
    sign = np.where(table["Faster"] == first, 1, -1)
    out = pd.DataFrame(sign[:, None] * (gains - usual * total[:, None]), columns=zones, index=table.index)
    out.insert(0, "Driver", first)
    out.insert(1, "Teammate", table[["Faster", "Slower"]].max(axis=1))
    out.insert(2, "Weekend", table["Year"].astype(str) + " " + table["Circuit"])
    out.insert(3, "Gap", sign * total)
    return out


def _products(values: np.ndarray, weekend: np.ndarray) -> np.ndarray:
    """Sums and counts of products: with itself, within a weekend, and between weekends."""
    whole = values.sum(axis=0)
    sums = np.array([values[weekend == w].sum(axis=0) for w in np.unique(weekend)])
    counts = np.array([(weekend == w).sum() for w in np.unique(weekend)])
    own, near, every = (values**2).sum(), (sums**2).sum(), (whole**2).sum()
    n = len(values)
    return np.array([own, near - own, every - near, n, (counts**2).sum() - n, n**2 - (counts**2).sum()])


def sources(profile: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """The share of the differences that is habit, weekend or one-off, with 95% intervals over pairs."""
    parts = np.array([_products(g[columns].to_numpy(), g["Weekend"].to_numpy())
                      for _, g in profile.groupby(["Driver", "Teammate"])])

    def split(p: np.ndarray) -> np.ndarray:
        own, near, far = (p[..., i] / p[..., i + 3] for i in range(3))
        return np.stack([far, near - far, own - near], axis=-1) / own[..., None]

    rng = np.random.default_rng(0)
    drawn = split(parts[rng.integers(len(parts), size=(DRAWS, len(parts)))].sum(axis=1))
    low, high = np.nanpercentile(drawn, [2.5, 97.5], axis=0)
    return pd.DataFrame({"Source": SOURCES, "Share": split(parts.sum(axis=0)), "Low": low, "High": high})


def strengths(profile: pd.DataFrame, zones: list[str], least: int = 8) -> pd.DataFrame:
    """Where each driver usually gains on a teammate, tested over weekends.

    Laps of one weekend are averaged first. Holds marks differences that stay
    clear of zero after allowing for how many were looked at (Holm's method).
    """
    rows = []
    for (driver, mate), group in profile.groupby(["Driver", "Teammate"]):
        weekends = group.groupby("Weekend")[zones].mean()
        n = len(weekends)
        if n < least:
            continue
        for zone in zones:
            mean, error = weekends[zone].mean(), weekends[zone].std(ddof=1) / np.sqrt(n)
            reach = stats.t.ppf(0.975, n - 1) * error
            sign = 1 if mean >= 0 else -1
            rows.append({"Driver": driver if sign > 0 else mate, "Teammate": mate if sign > 0 else driver,
                         "Zone": zone, "Weekends": n, "Gain": abs(mean), "Low": abs(mean) - reach,
                         "High": abs(mean) + reach, "P": 2 * stats.t.sf(abs(mean) / error, n - 1)})
    table = pd.DataFrame(rows).sort_values("P", ignore_index=True)
    adjusted = np.maximum.accumulate(table["P"] * (len(table) - np.arange(len(table)))).clip(upper=1)
    return table.assign(Holds=adjusted < 0.05)
