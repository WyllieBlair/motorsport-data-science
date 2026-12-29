"""Expected race pace from qualifying and from earlier races in the same season.

All pace is a fraction of a lap slower than the field average, so circuits of
different lengths can be compared.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class FormModel:
    slope: float  # race pace gap per unit of qualifying gap
    trust: float  # weight given to form once many races have been seen
    half_life: float  # races after which a result counts half as much
    patience: float  # races needed before form gets half its full weight
    sd: float = 0.0  # spread of actual race pace around the prediction


def form(history: pd.DataFrame, half_life: float) -> pd.DataFrame:
    """Each driver's weighted average race pace before every race of the season.

    `history` has Year, Round, Driver and RacePace. Returns Form and Seen (the
    weighted number of races behind it) in the same row order. A row never uses
    its own race or a later one.
    """
    out = pd.DataFrame({"Form": 0.0, "Seen": 0.0}, index=history.index)
    for _, rows in history.groupby(["Year", "Driver"]):
        rounds, pace = rows["Round"].to_numpy(), rows["RacePace"].to_numpy(float)
        for index, now in zip(rows.index, rounds):
            past = (rounds < now) & ~np.isnan(pace)
            weights = 0.5 ** ((now - rounds[past]) / half_life)
            if past.any():
                out.loc[index] = (weights @ pace[past]) / weights.sum(), weights.sum()
    return out


def centred(values: pd.Series, table: pd.DataFrame) -> pd.Series:
    return values - values.groupby([table["Year"], table["Round"]]).transform("mean")


def predict(table: pd.DataFrame, model: FormModel) -> pd.Series:
    """Expected race pace for every row. Drivers with no qualifying lap rely on form."""
    seen = form(table, model.half_life)
    quali = centred(table["QualiPace"], table) * model.slope
    weight = model.trust * seen["Seen"] / (seen["Seen"] + model.patience)
    mixed = (1 - weight) * quali + weight * seen["Form"]
    return centred(mixed.fillna(seen["Form"].where(seen["Seen"] > 0, 0.0)), table)


def robust_sd(values: pd.Series) -> float:
    return float(1.4826 * (values - values.median()).abs().median())


def fit_form(table: pd.DataFrame, use_form: bool = True) -> FormModel:
    """Choose the settings with the smallest average error on `table`."""
    options = [FormModel(slope, trust, half_life, patience)
               for slope in np.linspace(0.6, 1.6, 11).round(1).tolist()
               for trust in (np.linspace(0.1, 1.0, 10).round(1).tolist() if use_form else [0.0])
               for half_life in ([3.0, 6.0, 12.0, 100.0] if use_form else [100.0])
               for patience in ([0.5, 1.0, 2.0, 4.0] if use_form else [1.0])]
    # Form depends only on the half-life, so work it out once for each.
    seen = {h: form(table, h) for h in {o.half_life for o in options}}
    quali, actual = centred(table["QualiPace"], table), table["RacePace"]
    known = quali.notna() & actual.notna()

    def error(option: FormModel) -> float:
        past = seen[option.half_life][known]
        weight = option.trust * past["Seen"] / (past["Seen"] + option.patience)
        guess = (1 - weight) * option.slope * quali[known] + weight * past["Form"]
        return float((guess - actual[known]).abs().mean())

    best = min(options, key=error)
    miss = (predict(table, best) - actual)[known]
    return FormModel(best.slope, best.trust, best.half_life, best.patience, robust_sd(miss))
