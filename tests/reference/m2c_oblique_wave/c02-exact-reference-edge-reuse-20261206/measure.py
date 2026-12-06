"""Measure the same exact clipping outputs for two reviewer implementations."""

from hashlib import sha256
import json
import os
from pathlib import Path
import random
import sys
import time

import galaxy_geometry3_general_reference as reference
from initial_geometry import catalog_points
from jitter_geometry import PeriodicCover
from jitter_reference import FacePairs, encode


def require(condition, label):
    if not condition:
        raise ValueError(label)


def pin(body):
    return {"bytes": len(body), "sha256": sha256(body).hexdigest()}


def capture(path, n):
    selected = json.loads((path / "case.json").read_bytes())
    body = (path / "catalog.txt").read_bytes()
    require(selected["n"] == n and selected["mesh"] == "jitter"
            and selected["motion"] == "fixed" and selected["wave"] == "standing"
            and sha256(body).hexdigest() == selected["catalog_sha256"],
            "the exact catalog of the original standing wave")
    cover = PeriodicCover(n, catalog_points(body, n))
    owners = sorted(cover.points)
    if n == 64:
        # Keep the sample independent of the clipping results and include
        # representative owners from all eight corners of the periodic box.
        generator = random.Random(20261206)
        indices = set(generator.sample(range(n**3), 256))
        indices.update(x*n*n + y*n + z for x in (0,n-1) for y in (0,n-1) for z in (0,n-1))
        owners = [owners[i] for i in sorted(indices)]
    clock = time.monotonic()
    cpu = time.process_time()
    digest = sha256()
    coverage = FacePairs() if n == 8 else None
    faces = 0
    size = 0
    for owner in owners:
        row, volume, exact_faces = cover.cell(owner)
        exact = [(key, sign, polygon.decode("ascii")) for key, sign, polygon in exact_faces]
        data = encode([row, str(volume), exact]) + b"\n"
        digest.update(data)
        size += len(data)
        faces += len(exact_faces)
        if coverage is not None:
            for key, sign, polygon in exact_faces:
                coverage.add(key, sign, polygon)
    if coverage is not None:
        require(coverage.finish() * 2 == faces, "every original face paired with exact reversal")
    return dict(n=n, owners=len(owners), catalogue=pin(body), incidences=faces,
                bytes=size, sha256=digest.hexdigest(), wall_seconds=time.monotonic()-clock,
                cpu_seconds=time.process_time()-cpu)


def main(root, mode, n8, n64):
    origin = Path(reference.__file__).resolve()
    require(origin.parent == root / mode, "the selected immutable comparison module")
    require(len(os.sched_getaffinity(0)) == int(os.environ["SLURM_CPUS_PER_TASK"]) == 1,
            "one physical CPU for both measurements")
    record = dict(mode=mode, source=pin(origin.read_bytes()),
                  cases=[capture(n8, 8), capture(n64, 64)])
    print(json.dumps(record, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    stage, label, first, second = sys.argv[1:]
    main(Path(stage).resolve(strict=True), label, Path(first), Path(second))
