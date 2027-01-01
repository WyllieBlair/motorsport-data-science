"""Put the real land, buildings and lakes around Interlagos for the race engineer page.

Ground height: Copernicus DEM GLO-30, a satellite height map. Track outline, pit
lane, buildings and lakes: OpenStreetMap, read from two public copies of it (the
Daylight Map Distribution for the track, Overture Maps for the rest).
The circuit file has no position on the Earth, so it is first turned and slid
until it lies on the OpenStreetMap track. The road's own heights come from car
positions, so the two sets of heights check each other.

Writes docs/race-engineer/land.json and results/land.json. Downloads are kept in
data/ (not in the repository). The first run reads 20 to 30 GB and takes about ten minutes.

Usage: pip install numpy scipy rasterio shapely pyarrow, then python land.py
"""

import json
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import rasterio
import shapely
from pyarrow import fs
from scipy import sparse
from scipy.ndimage import map_coordinates
from scipy.optimize import least_squares
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree

HERE = Path(__file__).parent
CACHE = HERE / "data"
PAGE = HERE.parents[1] / "docs" / "race-engineer"
DEM = "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S24_00_W047_00_DEM/Copernicus_DSM_COG_10_S24_00_W047_00_DEM.tif"
DAYLIGHT = "daylight-openstreetmap/parquet/osm_features/release=v1.58/type=way"
OVERTURE = "overturemaps-us-west-2/release/2026-12-16.0/"  # Overture deletes old releases: change this to a current one
WEST, SOUTH, EAST, NORTH = -46.712, -23.714, -46.684, -23.690
LAT, LON = -23.7036, -46.6997  # middle of the local flat map
CHICANES = {189535481, 638329117}  # used by motorbikes only
MARGIN = 450  # metres of land kept around the track
CELL = 10  # metres between stored heights
FINE = 5  # metres between heights while they are being worked out
ROAD, LAND = 9, 60  # metres from the middle of the road: cars decide up to the first, the satellite from the second
SMOOTH = 30.0  # how much bending of the ground costs
SMALLEST = 80  # square metres, smaller buildings are left out
ASSUMED = 5.0  # metres, height of a building that has none
GROUNDS = 60  # metres outside the track that still count as the circuit's grounds


def s3() -> fs.S3FileSystem:
    return fs.S3FileSystem(anonymous=True, region="us-west-2", proxy_options=os.environ.get("HTTPS_PROXY"),
                           tls_ca_file_path=os.environ.get("SSL_CERT_FILE"))


def files(store: fs.S3FileSystem, folder: str) -> list[str]:
    return [f.path for f in store.get_file_info(fs.FileSelector(folder)) if f.size]


def raceways() -> list[dict]:
    """Every raceway drawn near the circuit. Daylight is not sorted by place, so all of it is searched."""
    kept = CACHE / "raceways.json"
    if kept.exists():
        return json.loads(kept.read_text())
    store = s3()

    def search(path: str) -> list[dict]:
        found, file = [], pq.ParquetFile(path, filesystem=store, pre_buffer=True)
        for group in range(file.num_row_groups):
            at = file.read_row_group(group, columns=["min_lon", "min_lat"])
            near = pc.and_(pc.and_(pc.greater(at["min_lon"], WEST), pc.less(at["min_lon"], EAST)),
                           pc.and_(pc.greater(at["min_lat"], SOUTH), pc.less(at["min_lat"], NORTH)))
            rows = pc.indices_nonzero(near)
            if not len(rows):
                continue
            tags = file.read_row_group(group, columns=["tags"])["tags"].take(rows).to_pylist()
            rows = [row for row, tag in zip(rows.to_pylist(), tags) if dict(tag).get("highway") == "raceway"]
            if rows:
                found += file.read_row_group(group, columns=["id", "tags", "wkt"]).take(pa.array(rows)).to_pylist()
        return found

    with ThreadPoolExecutor(10) as pool:
        ways = [{**way, "tags": dict(way["tags"])} for part in pool.map(search, files(store, DAYLIGHT)) for way in part]
    kept.write_text(json.dumps(ways))
    return ways


def overture(kind: str) -> list[dict]:
    """Everything of one kind near the circuit. Overture is sorted by place, so only a few blocks are read."""
    kept = CACHE / f"{kind.split('=')[-1]}.parquet"
    if not kept.exists():
        store = s3()

        def search(path: str) -> list[pa.Table]:
            file, tables = pq.ParquetFile(path, filesystem=store), []
            names = [file.metadata.schema.column(i).path for i in range(file.metadata.num_columns)]
            x0, x1, y0, y1 = (names.index(f"bbox.{side}") for side in ("xmin", "xmax", "ymin", "ymax"))
            for group in range(file.num_row_groups):
                limits = [file.metadata.row_group(group).column(i).statistics for i in (x0, x1, y0, y1)]
                if limits[0].min > EAST or limits[1].max < WEST or limits[2].min > NORTH or limits[3].max < SOUTH:
                    continue
                table = file.read_row_group(group)
                box = table["bbox"].combine_chunks()
                side = {name: pc.struct_field(box, name) for name in ("xmin", "xmax", "ymin", "ymax")}
                tables.append(table.filter(pc.and_(
                    pc.and_(pc.less(side["xmin"], EAST), pc.greater(side["xmax"], WEST)),
                    pc.and_(pc.less(side["ymin"], NORTH), pc.greater(side["ymax"], SOUTH)))))
            return tables

        with ThreadPoolExecutor(24) as pool:
            tables = [table for part in pool.map(search, files(store, OVERTURE + kind)) for table in part]
        pq.write_table(pa.concat_tables(tables), kept)
    return pq.read_table(kept).to_pylist()


def heights() -> tuple[np.ndarray, rasterio.Affine]:
    kept = CACHE / "dem.tif"
    if not kept.exists():
        urllib.request.urlretrieve(DEM, kept)
    with rasterio.open(kept) as file:
        return file.read(1).astype(float), file.transform


# Metres in one degree here, on the WGS84 shape of the Earth.
_sin = np.sin(np.radians(LAT))
_w = np.sqrt(1 - 0.00669437999 * _sin**2)
DEGREE = np.radians(1) * 6378137 * np.array([np.cos(np.radians(LAT)) / _w, (1 - 0.00669437999) / _w**3])


def flat(degrees: np.ndarray) -> np.ndarray:
    return (np.asarray(degrees, float)[:, :2] - [LON, LAT]) * DEGREE


def dense(points: np.ndarray, closed: bool) -> np.ndarray:
    """The same line with a point about every metre."""
    ends = np.roll(points, -1, axis=0) if closed else points[1:]
    return np.concatenate([a + (b - a) * np.linspace(0, 1, max(1, round(np.hypot(*(b - a)))), endpoint=False)[:, None]
                           for a, b in zip(points, ends)])


def turn(points: np.ndarray, angle: float) -> np.ndarray:
    c, s = np.cos(angle), np.sin(angle)
    return points @ np.array([[c, s], [-s, c]])


def register(middle: np.ndarray, drawn: np.ndarray) -> tuple[np.ndarray, dict]:
    """Turn and slide the circuit onto the drawn track. Its size is left alone, and checked separately."""
    line, tree = dense(middle, True), cKDTree(drawn)

    def away(fit: np.ndarray) -> np.ndarray:
        return tree.query(turn(line, fit[0]) * (fit[3] if len(fit) > 3 else 1) + fit[1:3])[0]

    tries = []
    for angle in np.radians(np.arange(0, 360, 15)):
        slide = drawn.mean(axis=0) - turn(line, angle).mean(axis=0)
        tries.append(least_squares(away, [angle, *slide], loss="soft_l1", f_scale=5, x_scale=[0.01, 1, 1]))
    best = min(tries, key=lambda t: t.cost).x
    sized = least_squares(away, [*best, 1], loss="soft_l1", f_scale=5, x_scale=[0.01, 1, 1, 0.01]).x
    left = away(best)
    return best, {"turn_degrees": np.degrees(best[0]), "middle_error_m": np.median(left), "rms_error_m": np.sqrt(np.mean(left**2)),
                  "error_95_m": np.percentile(left, 95), "worst_error_m": left.max(), "size_difference_percent": 100 * (sized[3] - 1)}


def ground(x: np.ndarray, y: np.ndarray, satellite: np.ndarray, away: np.ndarray, road: np.ndarray, lakes: list) -> np.ndarray:
    """Smooth ground that runs through the road's heights and follows the satellite away from it."""
    rows, cols = satellite.shape
    trust = np.clip((away - ROAD) / (LAND - ROAD), 0, 1) ** 2
    want = satellite.copy()
    for shape, level in lakes:
        wet = shapely.contains_xy(shape, x, y)
        want[wet], trust[wet] = level, 300
    on = away < ROAD
    want[on], trust[on] = road[on], 1000

    def bend(n: int) -> sparse.csr_matrix:
        return sparse.diags([1.0, -2.0, 1.0], [0, 1, 2], shape=(n - 2, n))

    across, down = sparse.kron(sparse.eye(rows), bend(cols)), sparse.kron(bend(rows), sparse.eye(cols))
    cost = sparse.diags(trust.ravel()) + SMOOTH * (across.T @ across + down.T @ down)
    return spsolve(cost.tocsc(), (trust * want).ravel()).reshape(rows, cols)


def shorten(shape: shapely.Polygon) -> list[int]:
    """A building in decimetres: middle, half sizes and angle if it is nearly a rectangle, else its corners."""
    box = shape.minimum_rotated_rectangle
    if shape.area > 0.8 * box.area:
        a, b, c = np.array(box.exterior.coords)[:3]
        size = np.sqrt(shape.area / box.area)  # keep the real floor area
        mid = (a + c) / 2
        return [*np.round(mid * 10), *np.round(np.array([np.hypot(*(b - a)), np.hypot(*(c - b))]) * 5 * size),
                round(np.degrees(np.arctan2(*(b - a)[::-1])) % 180)]
    ring = np.round(np.array(shapely.geometry.polygon.orient(shape.simplify(1.2)).exterior.coords)[:-1] * 10)
    return [*ring[0], *np.diff(ring, axis=0).ravel()]


def main() -> None:
    CACHE.mkdir(exist_ok=True)
    circuit = json.loads((PAGE / "circuit.json").read_text())
    middle, height = np.array(circuit["middle"]), np.array(circuit["height"])
    ways = [way for way in raceways() if way["tags"].get("sport") != "karting" and way["tags"].get("sport") != "drag_racing"
            and "service" not in way["tags"] and way["id"] not in CHICANES]
    for way in ways:
        way["line"] = flat(shapely.get_coordinates(shapely.from_wkt(way["wkt"])))
    pits = [way["line"] for way in ways if way["tags"].get("name") == "Pit Lane"]
    drawn = np.concatenate([dense(way["line"], False) for way in ways if way["tags"].get("name") != "Pit Lane"])
    fit, report = register(middle, drawn)

    def here(degrees: np.ndarray) -> np.ndarray:
        return turn(flat(degrees) - fit[1:3], -fit[0])

    table, place = heights()

    def satellite(points: np.ndarray) -> np.ndarray:
        degrees = (turn(points, fit[0]) + fit[1:3]) / DEGREE + [LON, LAT]
        return map_coordinates(table, [(degrees[:, 1] - place.f) / place.e - 0.5, (degrees[:, 0] - place.c) / place.a - 0.5], order=1)

    seen = satellite(middle)
    gap = seen - height
    report |= {"satellite_minus_cars_m": gap.mean(), "height_spread_m": gap.std(), "height_correlation": np.corrcoef(seen, height)[0, 1],
               "worst_low_m": (gap - gap.mean()).min(), "worst_high_m": (gap - gap.mean()).max(),
               "range_cars_m": np.ptp(height), "range_satellite_m": np.ptp(seen), "zero_of_cars_m": circuit["base"]}

    low, high = np.floor((middle.min(axis=0) - MARGIN) / CELL) * CELL, np.ceil((middle.max(axis=0) + MARGIN) / CELL) * CELL
    edge = shapely.box(*low, *high)
    x, y = np.meshgrid(np.arange(low[0], high[0] + 1, FINE), np.arange(low[1], high[1] + 1, FINE))
    spots = np.column_stack([x.ravel(), y.ravel()])
    line = dense(middle, True)
    along = np.interp(np.arange(len(line)) / len(line) * len(middle), np.arange(len(middle) + 1), [*height, height[0]])
    away, nearest = cKDTree(line).query(spots)
    sky = (satellite(spots) - gap.mean()).reshape(x.shape)

    def shape(row: dict) -> shapely.Geometry:
        return shapely.transform(shapely.from_wkb(row["geometry"]), here)

    lakes = []
    for row in overture("theme=base/type=water"):
        if row["class"] in ("lake", "water", "pond") and edge.contains(lake := shape(row)):
            lake = lake.simplify(0.8)
            lakes.append((lake, round(float(np.median(sky[shapely.contains_xy(lake, x, y)])), 2)))
    land = ground(x, y, sky, away.reshape(x.shape), along[nearest].reshape(x.shape), lakes)
    report["ground_minus_satellite_far_m"] = float(np.std((land - sky)[away.reshape(x.shape) > LAND]))

    lap = shapely.Polygon(middle)
    pit = max(pits, key=len)
    pit = turn(pit - fit[1:3], -fit[0])
    # Half the road is at most 9 m wide, half the pit lane 4.
    tarmac = shapely.union_all([lap.exterior.buffer(9.5), shapely.LineString(pit).buffer(5)])
    close, far, missing = [], [], {"close": 0, "far": 0}
    for row in overture("theme=buildings/type=building"):
        if row["sources"][0]["dataset"] != "OpenStreetMap" or row["is_underground"]:
            continue  # the others were found by software in photos, and some lie on the road
        plan = shape(row)
        if plan.geom_type != "Polygon" or not edge.contains(plan) or plan.area < SMALLEST:
            continue
        plan = plan.difference(tarmac)
        if plan.geom_type != "Polygon" or plan.area < SMALLEST:
            continue
        inside = lap.distance(plan) < GROUNDS
        missing["close" if inside else "far"] += row["height"] is None
        (close if inside else far).append([round((row["height"] or ASSUMED) * 10), *map(int, shorten(plan))])

    step = CELL // FINE
    grid = np.round(land[::step, ::step] * 50).astype(int)
    change = np.diff(grid, axis=1, prepend=0)
    change[1:, 0] = np.diff(grid[:, 0])  # a row starts from the start of the row before
    rounded = {key: round(float(value), 4) for key, value in report.items()}
    sizes = {"close": len(close), "far": len(far), "without_height": missing, "assumed_height_m": ASSUMED, "lakes": len(lakes)}
    (PAGE / "land.json").write_text(json.dumps({
        "credit": "© OpenStreetMap contributors (ODbL). Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence "
                  "and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.",
        "note": f"Metres, same axes as circuit.json. Heights are in fiftieths of a metre, each the change from the one before. "
                f"Buildings are in decimetres, height first. {missing['close'] + missing['far']} of {len(close) + len(far)} "
                f"buildings have no height in the source and are given {ASSUMED:.0f} m.",
        "x": int(low[0]), "y": int(low[1]), "cell": CELL, "cols": grid.shape[1], "rows": grid.shape[0],
        "heights": change.ravel().tolist(),
        "pit": np.round(pit, 1).tolist(), "lakes": [{"level": level, "shore": np.round(np.array(lake.exterior.coords)[:-1], 1).tolist()}
                                                    for lake, level in lakes],
        "close": close, "far": far}, ensure_ascii=False, separators=(",", ":")) + "\n")
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "land.json").write_text(json.dumps({**rounded, "buildings": sizes}, indent=2) + "\n")
    print(json.dumps({**rounded, "buildings": sizes}, indent=2))


if __name__ == "__main__":
    main()
