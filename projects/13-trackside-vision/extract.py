"""Pull the front camera and both cars' GPS out of one RACECAR recording.

Reads the 30 GB recording once and writes about 3 GB to data/racecar/.

Usage: python extract.py path/to/M-MULTI-SLOW-KAIST.db3
"""

import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
from rosbags.typesys import Stores, get_typestore

DATA = Path(__file__).parents[2] / "data" / "racecar"
CAMERA, IMAGE = "/vehicle_8/camera/front_left_center/camera_info", "/vehicle_8/camera/front_left_center/image/compressed"
CARS = {"/vehicle_8/local_odometry": "camera_car", "/vehicle_4/local_odometry": "car_ahead"}


def main() -> None:
    types = get_typestore(Stores.ROS2_GALACTIC)
    bag = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
    topics = {i: (name, kind) for i, name, kind in bag.execute("SELECT id, name, type FROM topics")}
    wanted = [i for i, (name, _) in topics.items() if name in {CAMERA, IMAGE, *CARS}]
    (DATA / "frames").mkdir(parents=True, exist_ok=True)

    tracks = {name: [] for name in CARS.values()}
    marks = ",".join("?" * len(wanted))
    for topic, data in bag.execute(f"SELECT topic_id, data FROM messages WHERE topic_id IN ({marks})", wanted):
        name, kind = topics[topic]
        if name == CAMERA and (DATA / "camera.json").exists():
            continue
        message = types.deserialize_cdr(data, kind)
        stamp = message.header.stamp.sec * 10**9 + message.header.stamp.nanosec
        if name == IMAGE:
            (DATA / "frames" / f"{stamp}.jpg").write_bytes(message.data.tobytes())
        elif name == CAMERA:
            fx, _, cx, _, fy, cy, *_ = message.k
            (DATA / "camera.json").write_text(json.dumps({
                "fx": fx, "fy": fy, "cx": cx, "cy": cy, "distortion": message.d[:4].tolist()}))
        else:
            p, q = message.pose.pose.position, message.pose.pose.orientation
            yaw = np.arctan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y**2 + q.z**2))
            tracks[CARS[name]].append((stamp, p.x, p.y, p.z, yaw, message.twist.twist.linear.x))
    for name, rows in tracks.items():
        rows.sort()
        np.savetxt(DATA / f"{name}.csv", rows, delimiter=",", header="stamp,x,y,z,yaw,speed", comments="",
                   fmt=["%d"] + ["%.4f"] * 5)


if __name__ == "__main__":
    main()
