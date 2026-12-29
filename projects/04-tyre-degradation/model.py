"""Tyre degradation model: cleaning, fitting and validation.

Lap time is modelled within one race as

    driver + compound + b_lap * lap number + b_traffic * in traffic
           + b_compound * tyre age

Lap number stands in for fuel burn and track evolution, which make cars faster
as the race goes on. It can be separated from tyre age only because drivers
stop on different laps, so tyres of different ages run on the same lap.
"""

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

DRY = ["SOFT", "MEDIUM", "HARD"]
TRAFFIC_GAP = 1.5  # seconds behind the car ahead at the line
MIN_STINT_LAPS = 8  # clean laps needed for a stint to be used
MIN_COMPOUND_STINTS = 4  # stints needed to estimate a compound's slope
CALIBRATION_LAPS = 5  # laps of a held-out stint used to set its pace level


def clean_laps(laps: pd.DataFrame) -> pd.DataFrame:
    """Keep representative green-flag laps on dry tyres, from one race."""
    laps = laps.sort_values(["LapNumber", "Time"]).copy()
    # Measured before filtering, so the car ahead is the real one.
    laps["Gap"] = laps.groupby("LapNumber")["Time"].diff()
    laps["Traffic"] = (laps["Gap"] < TRAFFIC_GAP).astype(int)

    keep = (
        (laps["LapNumber"] > 1)
        & laps["LapTime"].notna()
        & laps["TyreLife"].notna()
        & laps["PitInTime"].isna()
        & laps["PitOutTime"].isna()
        & (laps["TrackStatus"].astype(str) == "1")
        & laps["IsAccurate"].astype(bool)
        & laps["Compound"].isin(DRY)
    )
    laps = laps[keep]
    # Mistakes and damage: more than 3% slower than the driver's median lap.
    median = laps.groupby("Driver")["LapTime"].transform("median")
    laps = laps[laps["LapTime"] < 1.03 * median]

    laps["StintId"] = laps["Driver"] + "-" + laps["Stint"].astype(int).astype(str)
    laps = laps[laps.groupby("StintId")["LapTime"].transform("size") >= MIN_STINT_LAPS]
    stints = laps.groupby("Compound")["StintId"].transform("nunique")
    return laps[stints >= MIN_COMPOUND_STINTS].reset_index(drop=True)


def fit(laps: pd.DataFrame):
    """OLS with standard errors clustered by driver."""
    formula = "LapTime ~ C(Driver) + LapNumber + Traffic + C(Compound) + C(Compound):TyreLife"
    groups = laps["Driver"].astype("category").cat.codes
    return smf.ols(formula, data=laps).fit(cov_type="cluster", cov_kwds={"groups": groups})


def degradation(result, laps: pd.DataFrame) -> pd.DataFrame:
    """Seconds lost per lap of tyre age for each compound, with 95% intervals."""
    ci = result.conf_int()
    rows = []
    for compound in [c for c in DRY if c in set(laps["Compound"])]:
        term = f"C(Compound)[{compound}]:TyreLife"
        subset = laps[laps["Compound"] == compound]
        rows.append({
            "Compound": compound,
            "SecPerLap": result.params[term],
            "Low": ci.loc[term, 0],
            "High": ci.loc[term, 1],
            "Stints": subset["StintId"].nunique(),
            "Laps": len(subset),
        })
    return pd.DataFrame(rows)


def validate(laps: pd.DataFrame, folds: int = 5) -> pd.DataFrame:
    """Predict the later laps of stints by drivers the model has never seen.

    The first few laps of each held-out stint set its pace level. The model then
    has to predict how that pace changes. Two baselines get the same laps:
    no change, and one shared trend per lap that ignores fuel and compound.
    """
    drivers = np.array(sorted(laps["Driver"].unique()))
    np.random.default_rng(0).shuffle(drivers)
    out = []
    for held_out in np.array_split(drivers, folds):
        test = laps[laps["Driver"].isin(held_out)]
        train = laps[~laps["Driver"].isin(held_out)]
        test = test[test["Compound"].isin(train["Compound"].unique())]
        params = fit(train).params

        centred = train[["LapTime", "TyreLife"]] - train.groupby("StintId")[
            ["LapTime", "TyreLife"]
        ].transform("mean")
        trend = (centred["LapTime"] * centred["TyreLife"]).sum() / (centred["TyreLife"] ** 2).sum()

        for stint_id, stint in test.groupby("StintId"):
            stint = stint.sort_values("LapNumber")
            slope = params[f"C(Compound)[{stint['Compound'].iloc[0]}]:TyreLife"]
            shapes = {
                "Model": (slope * stint["TyreLife"] + params["LapNumber"] * stint["LapNumber"]
                          + params["Traffic"] * stint["Traffic"]),
                "Shared trend": trend * stint["TyreLife"],
                "No change": 0 * stint["TyreLife"],
            }
            row = pd.DataFrame({"StintId": stint_id, "LapNumber": stint["LapNumber"]})
            for name, shape in shapes.items():
                level = (stint["LapTime"] - shape).iloc[:CALIBRATION_LAPS].mean()
                row[name] = stint["LapTime"] - (level + shape)
            out.append(row.iloc[CALIBRATION_LAPS:])
    return pd.concat(out, ignore_index=True)
