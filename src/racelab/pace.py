"""Race pace: who was quickest over a race once unrepresentative laps are removed.

Three measures of the same race, each fairer than the last:

    AllLaps   mean of all laps, pit stops and safety cars included
    Clean     median of the laps kept by tyres.clean_laps
    Adjusted  each driver's level in the tyre model, which compares drivers on
              the same tyre, tyre age and race lap, and in clear air
"""

import numpy as np
import pandas as pd

from racelab.tyres import clean_laps, fit

MEASURES = ["AllLaps", "Clean", "Adjusted"]
MIN_LAPS = 15  # clean laps a driver needs to be ranked
BLOCK = 10  # laps resampled together, because neighbouring laps are alike
MIN_SEPARATION = 0.15
FULL_DISTANCE = 0.9  # share of the race a driver must cover to have an all-laps average
STOPPED = 3  # a lap this many times the usual length means the race was halted
HALF_LAPS = 8  # clean laps needed in each half of the race to compare halves


def separation(clean: pd.DataFrame) -> float:
    """Share of the lap number's variation that the other model terms cannot explain.

    Near zero, everyone stopped at about the same time, so fuel burn and tyre
    wear cannot be told apart and the adjusted pace means nothing.
    """
    compound = pd.get_dummies(clean["Compound"], dtype=float)
    others = pd.concat([pd.get_dummies(clean["Driver"], dtype=float), compound, clean["Traffic"],
                        compound.mul(clean["TyreLife"], axis=0)], axis=1).to_numpy(dtype=float)
    lap = clean["LapNumber"].to_numpy(dtype=float)
    left = lap - others @ np.linalg.lstsq(others, lap, rcond=None)[0]
    return float(left.var() / lap.var())


def driver_levels(params, drivers) -> pd.Series:
    """Model pace of each driver. Only the gaps between drivers mean anything."""
    # The first driver alphabetically is the regression's reference, at zero.
    return pd.Series({d: params.get(f"C(Driver)[T.{d}]", 0.0) for d in drivers})


def measures(raw: pd.DataFrame, clean: pd.DataFrame) -> pd.DataFrame:
    """Seconds per lap behind the quickest driver on each measure."""
    laps = clean["Driver"].value_counts()
    ranked = sorted(laps[laps >= MIN_LAPS].index)
    # A lap with a time missing is left out for everyone, or a driver whose slow
    # lap was never recorded would look quick.
    times = raw.pivot(index="LapNumber", columns="Driver", values="LapTime")
    still_running = times[::-1].notna().cummax()[::-1]
    missing = (times.isna() & still_running).any(axis=1)
    # Red flags: some drivers' laps include the wait and others' do not.
    stopped = times.max(axis=1) > STOPPED * raw["LapTime"].median()
    times = times[~missing & ~stopped]
    # An early retirement misses the slow laps under later safety cars.
    distance = raw.groupby("Driver")["LapNumber"].max()
    average = times.mean().where(distance >= FULL_DISTANCE * distance.max())
    table = pd.DataFrame({
        "AllLaps": average[ranked],
        "Clean": clean.groupby("Driver")["LapTime"].median()[ranked],
        "Adjusted": driver_levels(fit(clean).params, ranked),
    })
    table = table - table.min()
    table["Laps"] = laps[ranked]
    return table.rename_axis("Driver")


def resample(clean: pd.DataFrame, drivers, runs: int, block: int = BLOCK) -> pd.DataFrame:
    """Refit the model on resampled laps: one row of driver levels per run.

    Each driver's laps are cut into blocks within a stint and drawn with
    replacement, so the spread shows how far the result rests on a few laps.
    """
    clean = clean.sort_values(["StintId", "LapNumber"]).reset_index(drop=True)
    model = fit(clean).model
    number = clean.groupby("StintId").cumcount() // block
    by_driver: dict = {}
    for (driver, _, _), rows in clean.groupby(["Driver", "StintId", number]).indices.items():
        by_driver.setdefault(driver, []).append(rows)

    rng = np.random.default_rng(0)
    levels = []
    for _ in range(runs):
        rows = np.concatenate([own[i] for own in by_driver.values()
                               for i in rng.integers(len(own), size=len(own))])
        params = np.linalg.lstsq(model.exog[rows], model.endog[rows], rcond=None)[0]
        levels.append(driver_levels(dict(zip(model.exog_names, params)), drivers))
    return pd.DataFrame(levels)


def half_race_change(clean: pd.DataFrame) -> pd.Series:
    """How much drivers' pace gaps change between halves of the race, in seconds.

    A good measure of pace should say much the same in both halves. Each
    driver's laps are adjusted with tyre, fuel and traffic effects learned from
    the other drivers only, so the adjustment cannot be tuned to the driver.
    """
    model = fit(clean).model
    x = pd.DataFrame(model.exog, columns=model.exog_names, index=clean.index)
    shared = [n for n in x if n != "Intercept" and not n.startswith("C(Driver)")]
    adjusted = pd.Series(0.0, index=clean.index)
    for driver, laps in clean.groupby("Driver"):
        others = (clean["Driver"] != driver).to_numpy()
        params = np.linalg.lstsq(model.exog[others], model.endog[others], rcond=None)[0]
        effects = pd.Series(params, index=x.columns)[shared]
        adjusted[laps.index] = laps["LapTime"] - x.loc[laps.index, shared] @ effects

    late = (clean["LapNumber"] > clean["LapNumber"].median()).map({False: "Early", True: "Late"})
    keys = [clean["Driver"], late]
    enough = (clean.groupby(keys).size().unstack(fill_value=0) >= HALF_LAPS).all(axis=1)
    change = {}
    for name, pace in {"Clean": clean["LapTime"].groupby(keys).median(),
                       "Adjusted": adjusted.groupby(keys).mean()}.items():
        halves = pace.unstack()[enough]
        halves = halves - halves.mean()
        change[name] = (halves["Early"] - halves["Late"]).abs().mean()
    return pd.Series(change)
