"""Time one full F01 geometry epoch and hash the native input it produces."""
import argparse
import hashlib
import json
import platform
import resource
from time import perf_counter

import numpy as np
import scipy
import m2b_periodic_geometry as geometry
import m2c_shared_face_spatial as spatial
from m2c_one_box import epoch, shear_velocity


def measure(n, time, reuse):
    options = {"reuse_ridges": True} if reuse else {}
    sample = spatial.positions(4, "original")
    epoch(sample, shear_velocity(sample), "deforming", 4, "original", time, **options)
    points = spatial.positions(n, "original")
    rates = shear_velocity(points)
    tessellations = []
    voronoi = geometry.Voronoi
    def timed_voronoi(*args, **kwargs):
        start = perf_counter()
        result = voronoi(*args, **kwargs)
        tessellations.append(perf_counter() - start)
        return result
    geometry.Voronoi = spatial.Voronoi = timed_voronoi
    try:
        start = perf_counter()
        mesh, covariance, centroid_velocity, cubic = epoch(points, rates, "deforming", n, "original", time, **options)
        elapsed = perf_counter() - start
    finally:
        geometry.Voronoi = spatial.Voronoi = voronoi
    if cubic or len(tessellations) != (1 if reuse else 2):
        raise ValueError("unexpected geometry path")
    native = b"M2CFEND1" + spatial.encode_fields(mesh, centroid_velocity, np.zeros(3), covariance)[8:]
    keys = np.column_stack((mesh["left"], mesh["right"], mesh["image"])).astype("<i8")
    return dict(n=n, time=time, seed=20261122, reuse_ridges=reuse, cells=len(mesh["vol"]), faces=len(mesh["area"]),
                native_sha256=hashlib.sha256(native).hexdigest(), native_bytes=len(native),
                face_keys_sha256=hashlib.sha256(keys.tobytes()).hexdigest(), geometry_seconds=elapsed,
                tessellation_seconds=tessellations, process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("n", type=int, choices=(8, 16, 32))
    parser.add_argument("time", type=float, choices=(.375, .875))
    parser.add_argument("--reuse-ridges", action="store_true")
    args = parser.parse_args()
    print(json.dumps(measure(args.n, args.time, args.reuse_ridges), sort_keys=True, allow_nan=False))
