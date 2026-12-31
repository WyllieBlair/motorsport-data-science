"""Turn the detections into distances and a racing line, and check them against GPS.

Needs only results/detections.csv. The example frame is redrawn if the frames
from extract.py are there.

Usage: python run.py
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from racelab.vision import smooth, undistort

HERE = Path(__file__).parent
ASSETS = HERE.parents[1] / "docs" / "assets"
FRAMES = HERE.parents[1] / "data" / "racecar" / "frames"
NAVY, PURPLE, WHITE, ACCENT, GRID = "#1b1446", "#4a2c9b", "#ffffff", "#ed2024", "#e2ddf0"

FAR = 140  # metres: the longest range tested
NEW_PASS = 3.0  # seconds without the car in view that start a new pass
LEARN = 2  # passes used to set the car's size and the camera's aim


def measure(table: pd.DataFrame, camera: dict) -> pd.DataFrame:
    """Angular size of each box and the direction of its centre."""
    middle = (table["Top"] + table["Bottom"]) / 2
    left, _ = undistort(table["Left"], middle, camera)
    right, _ = undistort(table["Right"], middle, camera)
    centre = (table["Left"] + table["Right"]) / 2
    _, top = undistort(centre, table["Top"], camera)
    _, bottom = undistort(centre, table["Bottom"], camera)
    return table.assign(Wide=right - left, High=bottom - top, Aim=(left + right) / 2)


def calibrate(seen: pd.DataFrame) -> dict:
    """The car's apparent size, and the camera's aim, from passes where GPS is used."""
    return {
        "height": float((seen["Ahead"] * seen["High"]).median()),
        "width": float((seen["Ahead"] * seen["Wide"]).median()),
        "aim": float((seen["Side"] / seen["Ahead"] + seen["Aim"]).median()),
    }


def estimate(seen: pd.DataFrame, fixed: dict) -> pd.DataFrame:
    """Distance and sideways position for every frame, found or not, from the frames up to it."""
    seen = seen.assign(FromHeight=fixed["height"] / seen["High"], FromWidth=fixed["width"] / seen["Wide"])
    seen["Both"] = np.sqrt(seen["FromHeight"] * seen["FromWidth"])
    seen.loc[~seen["Found"], ["FromHeight", "FromWidth", "Both"]] = np.nan
    seen[["Measured", "Direction"]] = np.nan
    for _, rows in seen.groupby("Pass"):
        hits = rows[rows["Found"]]
        seen.loc[rows.index, "Measured"] = np.exp(smooth(hits["Time"], np.log(hits["Both"]), rows["Time"]))
        seen.loc[rows.index, "Direction"] = smooth(hits["Time"], fixed["aim"] - hits["Aim"], rows["Time"])
    # The latest sighting gives the direction best. The line fills in the frames without one.
    direction = (fixed["aim"] - seen["Aim"]).where(seen["Found"], seen["Direction"])
    return seen.assign(MeasuredSide=seen["Measured"] * direction)


def errors(seen: pd.DataFrame, columns: list[str]) -> dict:
    out = {}
    for column in columns:
        off = (seen[column] / seen["Ahead"] - 1).abs()
        out |= {f"{column}Percent": 100 * off.median(), f"{column}P90": 100 * off.quantile(0.9)}
    return out


def line_errors(seen: pd.DataFrame) -> pd.DataFrame:
    """Where the measurement puts the car on the map, and how far off its path that is."""
    cos, sin = np.cos(seen["Yaw"]), np.sin(seen["Yaw"])
    ahead, side = seen["Measured"] + 2.235, seen["MeasuredSide"] + 0.121
    x = seen["X"] + ahead * cos - side * sin
    y = seen["Y"] + ahead * sin + side * cos
    dx, dy = x - seen["OtherX"], y - seen["OtherY"]
    across = -dx * np.sin(seen["OtherYaw"]) + dy * np.cos(seen["OtherYaw"])
    return seen.assign(MapX=x, MapY=y, Across=across)


def style(ax) -> None:
    ax.set_facecolor(WHITE)
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=NAVY)


def plot_distance(test: pd.DataFrame, path: Path) -> None:
    passes = list(test.groupby("Pass"))
    fig, axes = plt.subplots(1, len(passes), figsize=(9, 4), sharey=True, layout="constrained", facecolor=WHITE,
                             width_ratios=[max(np.ptp(rows["Time"]), 8) for _, rows in passes], squeeze=False)
    for i, (ax, (_, rows)) in enumerate(zip(axes[0], passes)):
        style(ax)
        time = rows["Time"] - rows["Time"].iloc[0]
        ax.plot(time, rows["Ahead"], color=NAVY, lw=2, label="GPS")
        ax.scatter(time, rows["Measured"], s=10, color=ACCENT, zorder=3, label="Camera")
        ax.set_title(f"Pass {i + 1}", loc="left", fontsize=11, fontweight="bold", color=NAVY)
        ax.set_xlabel("Seconds", color=NAVY)
        ax.set_ylim(0, FAR + 15)
    axes[0, 0].set_ylabel("Distance to the car ahead, metres", color=NAVY)
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="outside upper left", ncols=2, frameon=False,
               labelcolor=NAVY)
    fig.savefig(path, dpi=200, facecolor=WHITE)
    plt.close(fig)


def plot_example(test: pd.DataFrame, path: Path) -> None:
    import cv2

    wanted = [40, 75, 110]
    fig, axes = plt.subplots(len(wanted), 1, figsize=(8, 7.6), layout="constrained", facecolor=WHITE)
    for ax, metres in zip(axes, wanted):
        near = test[((test["Ahead"] - metres).abs() < 8) & test["Measured"].notna() & test["Found"]]
        off = (near["Measured"] / near["Ahead"] - 1).abs()
        row = near.loc[(off - off.median()).abs().idxmin()]  # a typical error, not the best one
        frame = cv2.cvtColor(cv2.imread(str(FRAMES / f"{int(row['Stamp'])}.jpg")), cv2.COLOR_BGR2RGB)
        x, y = (row["Left"] + row["Right"]) / 2, (row["Top"] + row["Bottom"]) / 2
        left = int(np.clip(x - 480, 0, frame.shape[1] - 960))
        top = int(np.clip(y - 150, 0, frame.shape[0] - 300))
        ax.imshow(frame[top:top + 300, left:left + 960])
        ax.add_patch(plt.Rectangle((row["Left"] - left, row["Top"] - top), row["Right"] - row["Left"],
                                   row["Bottom"] - row["Top"], fill=False, ec=ACCENT, lw=2.5))
        ax.set_title(f"Camera {row['Measured']:.0f} m, GPS {row['Ahead']:.0f} m", loc="left", fontsize=12,
                     fontweight="bold", color=NAVY)
        ax.axis("off")
    fig.savefig(path, dpi=130, facecolor=WHITE, pil_kwargs={"quality": 85})
    plt.close(fig)


def load(path: Path, camera: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Frames with the car in view, numbered by pass, and frames without it."""
    table = measure(pd.read_csv(path).sort_values("Time"), camera)
    view = table[table["InView"] & (table["Ahead"] < FAR)].copy()
    view["Pass"] = (view["Time"].diff() > NEW_PASS).cumsum() + 1
    return view, table[table["OutOfView"]]


def compare(camera: dict) -> pd.DataFrame:
    """The same test for each detector setting saved by detect.py, each with its own calibration."""
    rows = []
    for path in sorted((HERE / "results").glob("detections*.csv")):
        view, empty = load(path, camera)
        learn, test = view[view["Pass"] <= LEARN], view[view["Pass"] > LEARN]
        found = line_errors(estimate(test, calibrate(learn[learn["Found"]])))
        rows.append({"Setting": path.stem, "WithDistance": found["Measured"].notna().mean(),
                     **errors(found, ["Measured"]), "LineMetres": found["Across"].abs().median(),
                     "FalseAlarms": int(empty["Found"].sum()), "Empty": len(empty)})
    return pd.DataFrame(rows)


def main() -> None:
    camera = json.loads((HERE / "results" / "camera.json").read_text())
    view, empty = load(HERE / "results" / "detections.csv", camera)
    learn, test = view[view["Pass"] <= LEARN], view[view["Pass"] > LEARN]

    fixed = calibrate(learn[learn["Found"]])
    print({k: round(v, 3) for k, v in fixed.items()})
    print("False alarms:", empty["Found"].sum(), "of", len(empty))
    check = errors(estimate(learn, fixed), ["FromHeight", "FromWidth", "Both", "Measured"])
    print("Learning passes:", {k: round(v, 1) for k, v in check.items()})

    found = line_errors(estimate(test, fixed))
    constant = float(learn["Ahead"].median())
    rows = []
    bands = [("All", 0, FAR), ("Under 50 m", 0, 50), ("50 to 80 m", 50, 80), ("80 to 110 m", 80, 110), ("110 to 140 m", 110, FAR)]
    for name, low, high in bands:
        part = found[found["Ahead"].between(low, high, inclusive="left")]
        rows.append({
            "Range": name, "Frames": len(part), "Found": part["Found"].mean(), "WithDistance": part["Measured"].notna().mean(),
            **errors(part, ["FromHeight", "FromWidth", "Both", "Measured"]),
            "MedianMetres": (part["Measured"] - part["Ahead"]).abs().median(),
            "Bias": (part["Measured"] - part["Ahead"]).median(),
            "LineMetres": part["Across"].abs().median(), "LineP90": part["Across"].abs().quantile(0.9),
            "ConstantPercent": 100 * (constant / part["Ahead"] - 1).abs().median(),
        })
    scores = pd.DataFrame(rows)
    print(scores.round(2).T.to_string())
    print(found.groupby("Pass").apply(lambda p: pd.Series({
        "Frames": len(p), "Measured": p["Measured"].notna().mean(), "Percent": 100 * (p["Measured"] / p["Ahead"] - 1).abs().median(),
        "Bias": (p["Measured"] - p["Ahead"]).median(), "Line": p["Across"].abs().median(),
        "LineBias": p["Across"].median()}), include_groups=False).round(2))
    seconds = ((found["Measured"] - found["Ahead"]) / found["Speed"]).abs()
    print("Gap error in seconds: median", round(seconds.median(), 3), "p90", round(seconds.quantile(0.9), 3))

    settings = compare(camera)
    print(settings.round(3).to_string())
    settings.round(3).to_csv(HERE / "results" / "settings.csv", index=False)
    scores.round(3).to_csv(HERE / "results" / "scores.csv", index=False)
    plot_distance(found, ASSETS / "trackside-vision.png")
    if FRAMES.exists():
        plot_example(found, ASSETS / "trackside-vision-frames.jpg")


if __name__ == "__main__":
    main()
