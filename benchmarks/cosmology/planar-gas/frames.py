"""Lossless reader for the planar-gas Rust output. Lengths are comoving Mpc/h."""
from pathlib import Path
import gzip
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "planar"))
from run_case import L, OM, START, epochs

FG = 0.16
MEAN = FG * 3 * OM / (8 * np.pi)


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Snapshot:
    def __init__(self, raw, start, epoch):
        self.epoch = epoch
        self.a, self.step, n, cells = raw[start:start+4]
        n, cells = int(n), int(cells)
        require(64 <= n <= cells < 3*n <= 3*128**2, "frame counts")
        self.z = 1/self.a - 1
        at = start + 4
        self.dm = raw[at:at+4*n].reshape(-1, 4)
        at += 4*n
        starts = np.empty(cells, dtype=int)
        for i in range(cells):
            starts[i] = at
            count = int(raw[at+3])
            require(3 <= count <= 100, "vertex count")
            at += 13 + 2*count
        self.raw = raw[start:at]
        self.end = at
        head = raw[starts[:, None] + np.arange(13)]
        self.parent, self.born, self.area, counts = head[:, :4].T
        self.x, self.centroid, self.u = head[:, 4:6], head[:, 6:8], head[:, 8:]
        self.mass = self.u[:, 0]
        self.density = self.mass / (L*self.area*MEAN)
        self.pressure = (2/3)*(self.u[:, 4] - 0.5*np.sum(self.u[:, 1:4]**2, axis=1)
                               / self.mass) / (self.area * L)
        self.vertex_counts = counts.astype(int)
        self.offset = np.cumsum(self.vertex_counts) - self.vertex_counts
        self.owner = np.repeat(np.arange(cells), self.vertex_counts)
        self.following = np.arange(1, len(self.owner)+1)
        self.following[self.offset + self.vertex_counts - 1] = self.offset
        index = (starts[self.owner] + 13 +
                 2*(np.arange(len(self.owner)) - self.offset[self.owner]))
        self.vertices = raw[index[:, None]+np.arange(2)]

    def check(self, side):
        n = side**2
        require(np.isfinite(self.raw).all() and len(self.dm) == n
                and np.all(self.area > 0) and np.all(self.mass > 0)
                and np.all(self.pressure > 0) and np.all(self.u[:, 3] == 0),
                "nonphysical state")
        require(np.all((self.x >= 0) & (self.x < L)) and
                np.all((self.dm[:, :2] >= 0) & (self.dm[:, :2] < L)), "periodic coordinates")
        require(np.array_equal(self.parent[:n], np.arange(n)) and np.all(self.born[:n] == 0)
                and np.all(self.born[n:] > 0) and np.all(self.born[n:] <= self.epoch)
                and np.all(self.parent[n:] >= 0)
                and np.all(self.parent[n:] < np.arange(n, len(self.born)))
                and np.all(np.diff(self.born) >= 0), "invalid genealogy")
        # Independent polygon area and first moment in a generator-relative chart.
        d = self.vertices - self.x[self.owner]
        following = d[self.following]
        cross = d[:, 0]*following[:, 1] - d[:, 1]*following[:, 0]
        area = 0.5 * np.add.reduceat(cross, self.offset)
        centroid = np.add.reduceat(cross[:, None]*(d+following), self.offset, axis=0)
        centroid = self.x + centroid/(6*area[:, None])
        error = float(np.max(np.abs(area / self.area - 1)))
        center = float(np.max(np.linalg.norm(centroid-self.centroid, axis=1)/np.sqrt(area)))
        require(error < 1e-8 and center < 1e-8 and abs(area.sum()/L**2-1) < 1e-10
                and abs(self.mass.sum()/(MEAN*L**3)-1) < 1e-10, "geometry or mass")
        return error, center

    def polygons(self):
        return np.split(self.vertices, self.offset[1:])


def frames(path, indices=None):
    raw = np.frombuffer(gzip.decompress(Path(path).read_bytes()), dtype="<f8")
    at = 0
    schedule = [START, *epochs()]
    for epoch in (range(len(schedule)) if indices is None else indices):
        s = Snapshot(raw, at, epoch)
        require(abs(s.a - schedule[epoch]) < 2e-15, "unexpected epoch")
        at = s.end
        yield s
    require(at == len(raw), "trailing bytes in frame archive")
