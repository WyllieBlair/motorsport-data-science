"""Lets Python drive the cars in car.c, many at a time. It is compiled the first time it is used, so it needs a C compiler and Node."""

import ctypes
import json
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
ROAD = json.loads(subprocess.run(["node", str(HERE / "road.mjs")], capture_output=True, text=True, check=True).stdout)
_build = tempfile.TemporaryDirectory()
subprocess.run(["cc", "-O3", "-march=native", "-ffast-math", "-shared", "-fPIC", "-o", f"{_build.name}/car.so", str(HERE / "car.c"), "-lm"], check=True)
_c = ctypes.CDLL(f"{_build.name}/car.so")
_c.length.restype = ctypes.c_double
_c.place.argtypes = [ctypes.c_void_p] + [ctypes.c_double] * 4
_c.slide.argtypes = [ctypes.c_void_p] + [ctypes.c_double] * 3


def _at(array: np.ndarray) -> ctypes.c_void_p:
    return ctypes.c_void_p(array.ctypes.data)


_keep = [np.array(ROAD[k], dtype=float) for k in ("middle", "low", "high", "slope")] + [np.array(ROAD["flap"], dtype=np.int32), np.array(ROAD["car"])]
_c.setup(*map(_at, _keep))
LONG, SEEN, PARTS = _c.length(), _c.seen_size(), 4
START = float(np.interp(ROAD["start"], [2, 3], np.cumsum(np.hypot(*(np.roll(_keep[0], -1, 0) - _keep[0]).T))[[1, 2]]))  # metres from the track's first point to the start line
_pool = ThreadPoolExecutor(PARTS)


class Cars:
    def __init__(self, n: int) -> None:
        self.n, self.size = n, _c.car_size()
        self.state = np.zeros(n * self.size, np.uint8)
        self.seen, self.last = np.zeros((2, n, SEEN), np.float32)  # what each driver sees now, and saw when its attempt ended
        self.reward, self.ended = np.zeros(n, np.float32), np.zeros(n, np.int32)

    def place(self, i: int, along: float, left: float, turn: float, speed: float) -> None:
        _c.place(self.state.ctypes.data + i * self.size, along, left, turn, speed)

    def look(self) -> np.ndarray:
        _c.look(_at(self.state), self.n, _at(self.seen))
        return self.seen

    def run(self, acts: np.ndarray, fresh: np.ndarray | None = None, most: int = 10**9) -> None:
        acts, share = np.ascontiguousarray(acts, np.float32), -(-self.n // PARTS)

        def part(j: int) -> None:
            _c.run(ctypes.c_void_p(self.state.ctypes.data + j * self.size), min(share, self.n - j), *(_at(x[j:]) for x in (acts, self.seen, self.reward, self.ended, self.last)),
                   None if fresh is None else _at(fresh[j:]), most)

        list(_pool.map(part, range(0, self.n, share))) if self.n > 1 else part(0)

    def tell(self, i: int = 0) -> np.ndarray:  # place, metres left of the middle, turn from the road, speed along and across, steering, pedal, metres covered, how fast it turns,
        # how fast the front and rear wheels go round, where it is, which way it points
        out = np.zeros(14)
        _c.tell(ctypes.c_void_p(self.state.ctypes.data + i * self.size), _at(out))
        return out

    def slide(self, steering: float, pedal: float, grip: float) -> None:
        _c.slide(ctypes.c_void_p(self.state.ctypes.data), steering, pedal, grip)
