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
from scipy.stats import t as student_t

DRY = ["SOFT", "MEDIUM", "HARD"]
TRAFFIC_GAP = 1.5  # seconds behind the car ahead at the line
MIN_STINT_LAPS = 8  # clean laps needed for a stint to be used
MIN_COMPOUND_STINTS = 4  # stints needed to estimate a compound's slope
CALIBRATION_LAPS = 5  # laps of a held-out stint used to set its pace level
DROP_LAPS = 5  # laps before a stop over which grip falls away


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
        & ~laps["PitIn"]
        & ~laps["PitOut"]
        & laps["Green"]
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


def fit_races(laps: pd.DataFrame):
    """Fit several races at one circuit, sharing the tyre effects between them.

    Drivers and fuel burn get their own effects in each race. A race in which
    tyre age cannot be told apart from lap number then adds nothing false.
    """
    if laps["Race"].nunique() == 1:
        return fit(laps)
    laps = laps.assign(Driver=laps["Race"] + " " + laps["Driver"])
    formula = "LapTime ~ C(Driver) + C(Race):LapNumber + Traffic + C(Compound) + C(Compound):TyreLife"
    groups = laps["Driver"].astype("category").cat.codes
    return smf.ols(formula, data=laps).fit(cov_type="cluster", cov_kwds={"groups": groups})


def stint_table(raw: pd.DataFrame) -> pd.DataFrame:
    """One row per stint of at least MIN_STINT_LAPS laps, from any number of races.

    `Chosen` marks stints ended by a stop under green. The others ended at the
    flag, in a retirement or under caution, so the tyre could have gone further.
    """
    raw = raw.sort_values(["Race", "Driver", "LapNumber"])
    stints = raw.groupby(["Race", "Driver", "Stint"], as_index=False).agg(
        Compound=("Compound", "first"), Age=("TyreLife", "max"), Laps=("LapNumber", "size"),
        EndLap=("LapNumber", "max"), Green=("Green", "last"))
    final = stints.groupby(["Race", "Driver"])["Stint"].transform("max") == stints["Stint"]
    stints["Chosen"] = ~final & stints["Green"]
    return stints[stints["Laps"] >= MIN_STINT_LAPS].reset_index(drop=True)


def typical_life(ages: pd.Series, chosen: pd.Series) -> float:
    """Median tyre age at a chosen stop (Kaplan-Meier), infinite if never reached."""
    surviving = 1.0
    for age in sorted(ages[chosen].unique()):
        surviving *= 1 - ((ages == age) & chosen).sum() / (ages >= age).sum()
        if surviving <= 0.5:
            return float(age)
    return np.inf


def late_drop(clean: pd.DataFrame, stints: pd.DataFrame, chosen: bool = True) -> pd.DataFrame:
    """How far the last laps before each chosen stop fall off the steady trend.

    Each race's trend is fitted without the last DROP_LAPS laps before the in
    lap, then compared with them. `ToGo` counts laps left before the in lap.
    With `chosen` false, it looks at the other stints instead, most of which ran
    to the flag. Within a stint, tyre age rises in step with lap number, so it covers fuel too.
    """
    keys = ["Race", "Driver", "Stint"]
    laps = clean.merge(stints[[*keys, "EndLap", "Chosen"]], on=keys)
    laps["ToGo"] = laps["EndLap"] - laps["LapNumber"]
    laps = laps[laps["Chosen"] == chosen]
    out = [pd.DataFrame({"Race": [], "StintId": [], "ToGo": [], "Excess": []})]
    for _, race in laps.groupby("Race"):
        early = race[race["ToGo"] > DROP_LAPS]
        if early.empty:
            continue
        race = race[race["StintId"].isin(early["StintId"]) & race["Compound"].isin(early["Compound"])]
        trend = smf.ols("LapTime ~ C(StintId) + Traffic + C(Compound):TyreLife", data=early).fit()
        race = race.assign(Excess=race["LapTime"] - trend.predict(race))
        out.append(race.loc[race["ToGo"].between(1, DROP_LAPS), ["Race", "StintId", "ToGo", "Excess"]])
    return pd.concat(out[1:] or out, ignore_index=True)


def drop_rate(late: pd.DataFrame) -> float:
    """Extra seconds lost per lap, over the last DROP_LAPS laps before a stop."""
    into_drop = DROP_LAPS + 1 - late["ToGo"]
    return max(float((into_drop * late["Excess"]).sum() / (into_drop**2).sum()), 0.0)


def pool(estimates, errors) -> dict[str, float]:
    """Average of several races' estimates, allowing for real differences between them.

    A random-effects average (DerSimonian-Laird), with the wider Hartung-Knapp
    95% interval. `Between` is the standard deviation of the true values.
    """
    estimates, variances = np.asarray(estimates, float), np.asarray(errors, float) ** 2
    n = len(estimates)
    if n < 2:
        raise ValueError("Pooling needs at least two races")
    weights = 1 / variances
    centre = (weights * estimates).sum() / weights.sum()
    excess = (weights * (estimates - centre) ** 2).sum() - (n - 1)
    between = max(excess / (weights.sum() - (weights**2).sum() / weights.sum()), 0.0)
    weights = 1 / (variances + between)
    mean = (weights * estimates).sum() / weights.sum()
    scatter = (weights * (estimates - mean) ** 2).sum() / (n - 1)
    margin = student_t.ppf(0.975, n - 1) * np.sqrt(max(scatter, 1.0) / weights.sum())
    return {"Mean": mean, "Low": mean - margin, "High": mean + margin,
            "Between": np.sqrt(between), "Races": n}
