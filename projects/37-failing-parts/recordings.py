"""Fetch a few of the raw vibration recordings, check the published measurements against them, and make the page's sounds.

python projects/37-failing-parts/recordings.py   # about 10 minutes the first time, as Zenodo limits the speed

The full set is 152 GB. Zenodo can send part of a file, so this reads ten recordings from each Paderborn bearing and
leaves the rest.
"""

import io
import json
import re
import time
import urllib.error
import urllib.request
import zipfile

import numpy as np
import pandas as pd
from scipy.io import loadmat
from scipy.signal import butter, resample_poly, sosfiltfilt

from racelab import vibration as vb
from run import DATA, PAGE, RESULTS

RECORD = "https://zenodo.org/api/records/10868257"
RAW = DATA / "raw"
PER_VOLT = 10  # g for each volt, from the rig's logs
SPREAD = np.linspace(0.02, 0.999, 10)  # where in its life each of the ten was made
HEARD, HEAR_RATE = {"B03", "B07", "B09", "B11", "B13", "B15", "B17"}, 12800
STAGES = {"New": 0, "A third of the way": 3, "Nine tenths of the way": 8, "The last minutes": 9}
SHOWN = "B09"  # the bearing in the chart of beats


class Remote(io.RawIOBase):
    """A file on Zenodo, read a part at a time."""

    def __init__(self, url):
        self.url, self.at = url, 0
        self.size = int(self._ask(0, 0).headers["Content-Range"].split("/")[1])

    def _ask(self, first, last):
        for wait in (5, 20, 60, 120, 0):
            try:
                return urllib.request.urlopen(urllib.request.Request(self.url, headers={"Range": f"bytes={first}-{last}"}), timeout=120)
            except urllib.error.HTTPError as error:
                if error.code != 429 or not wait:
                    raise
                time.sleep(wait)

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, offset, whence=0):
        self.at = offset + (0, self.at, self.size)[whence]
        return self.at

    def readinto(self, space):
        if self.at >= self.size:
            return 0
        got = self._ask(self.at, min(self.at + len(space), self.size) - 1).read()
        space[: len(got)] = got
        self.at += len(got)
        return len(got)


def fetch():
    RAW.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(RECORD, timeout=120) as reply:
        files = {f["key"]: f["links"]["self"] for f in json.load(reply)["files"] if f["key"].endswith(".zip")}
    for name in sorted({key[:3] for key in files}):
        if len(list(RAW.glob(f"{name}_[0-9]*.npz"))) >= len(SPREAD):
            continue
        listed = []
        for key in sorted(k for k in files if k.startswith(name)):
            z = zipfile.ZipFile(io.BufferedReader(Remote(files[key]), 1 << 19))
            for item in z.infolist():
                if item.filename.endswith("_operatingConditions.csv"):
                    (RAW / f"{name}_operatingConditions.csv").write_bytes(z.read(item))
                elif item.filename.endswith(".mat"):
                    listed.append((z, item))
        for q in SPREAD:
            z, item = listed[int(q * (len(listed) - 1))]
            path = RAW / f"{name}_{int(re.search(r'M(\d+)', item.filename)[1])}.npz"
            if not path.exists():
                held = loadmat(io.BytesIO(z.read(item)))
                np.savez(path, A=held["accHorizRear_A"].ravel().astype("f4"), C=held["accHorizFrontal_C"].ravel().astype("f4"))


def kept(name: str) -> list[tuple[int, np.ndarray, int, float]]:
    """Number, vibration in g, samples a second and turns a second of each recording kept from one bearing."""
    speed = pd.read_csv(RAW / f"{name}_operatingConditions.csv")["meanAbs_speed / rpm"] / 60
    numbers = sorted(int(p.stem.split("_")[1]) for p in RAW.glob(f"{name}_[0-9]*.npz"))
    rate = 128000 if int(name[1:]) <= 9 else 64000
    return [(k, np.load(RAW / f"{name}_{k}.npz")["A"] * PER_VOLT, rate, speed[k - 1]) for k in numbers]


def check():
    """Work out the published numbers again from the raw recordings."""
    with zipfile.ZipFile(vb.download(DATA)) as z:
        published = np.load(io.BytesIO(z.read(f"{vb.FOLDER}conf_X_pb.npy")))
        rows = pd.read_csv(io.BytesIO(z.read(f"{vb.FOLDER}conf_meta_pb.csv")))
    worst, compared = 0, 0
    for name, part in rows.groupby("bearing"):
        name = name[3:]
        dropped = len(pd.read_csv(RAW / f"{name}_operatingConditions.csv")) - len(part)  # the warm-up
        for k, signal, rate, turns in kept(name):
            if k > dropped:
                again = vb.measure(signal / PER_VOLT, rate, max(turns, 1))
                worst = max(worst, np.abs(again - published[part.index[k - 1 - dropped]]).max())
                compared += 1
    print(f"{compared} recordings compared, largest difference {worst:.1e}")


def sounds():
    PAGE.mkdir(exist_ok=True)
    turning = {}  # turns a minute of the shaft in each sound, which the page needs to tell which part is hit
    for name in sorted(HEARD):
        ten = kept(name)
        turning[name] = [round(float(ten[i][3]) * 60, 1) for i in STAGES.values()]
        clips = [resample_poly(ten[i][1] - ten[i][1].mean(), 1, ten[i][2] // HEAR_RATE) for i in STAGES.values()]
        loudest = max(np.percentile(np.abs(c), 99.9) for c in clips)  # one volume for all four, so they compare fairly
        np.concatenate([np.clip(c / loudest, -1, 1) * 32767 for c in clips]).astype("<i2").tofile(PAGE / f"{name}.bin")
    (PAGE / "turns.json").write_text(json.dumps(turning) + "\n", encoding="utf-8")


def beats():
    """How strongly the shown bearing's vibration swells at each multiple of shaft speed, when new and at the end."""
    found, ten = {}, kept(SHOWN)
    steps = np.arange(0.5, 20, 0.05)
    for label, i in (("New", 0), ("Failing", -1)):
        _, signal, rate, turns = ten[i]
        band = sosfiltfilt(butter(4, [2000, 10000], "band", fs=rate, output="sos"), signal - signal.mean())
        f, swell = vb.envelope(band, rate)
        cell = np.digitize(f / turns, steps)
        found[label] = [swell[cell == j].max() * 1000 for j in range(1, len(steps))]
    pd.DataFrame({"order": steps[:-1] + 0.025, **found}).round(3).to_csv(RESULTS / "beats.csv", index=False)


if __name__ == "__main__":
    fetch()
    check()
    sounds()
    beats()
