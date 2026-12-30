"""One real C2 trajectory or reference frame on REANA. Outputs retain ID order."""
from collections import Counter
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

import numpy as np

from cosmic_groups import require
from lineage import INITIAL, WIDTH, components, epoch, pack, tracked
from measure import ORIGINS, read_reference
from opening import BUILD, SOURCE, origin

OUTPUTS = {0: 1/21, 1: 1/11}
BOX = Path("box")


def digest(raw):
    return sha256(raw).hexdigest()


def export(side, index, a, dm, sequence):
    """Both implementations provide the same seven columns in original dark ID order."""
    epoch(a, OUTPUTS[index])
    n = side**3
    require(dm.shape == (n, 7) and np.all(dm[:, 0] == dm[0, 0]), "equal dark masses")
    labels = components(dm[:, 1:4], side)
    sizes = Counter(labels.tolist())
    name = f"groups-{index}.gz"
    mapping = pack(labels, 1, name)
    raw = dm[:, 1:].astype("<f8").tobytes()
    data = gzip.compress(raw, compresslevel=2, mtime=0)
    Path(f"phase-{index}.gz").write_bytes(data)
    return dict(a=a, side=side, index=index, particle_mass=dm[0, 0], mapping=mapping,
                phase_sha256=digest(data), uncompressed=digest(raw),
                singletons=sum(v == 1 for v in sizes.values()), groups=len(sizes),
                largest=sorted(sizes.values(), reverse=True)[:10],
                rows_moved=int(np.count_nonzero(sequence != np.arange(n))))


def install():
    report = Path("build.json").read_bytes()
    require(digest(report) == BUILD, "build record")
    info = json.loads(report)
    require(info["revision"] == SOURCE and info["status"] == "finished"
            and all(item["status"] == 0 for item in info["commands"]), "verified build")
    tar = Path("solver.gz").read_bytes()
    require(digest(tar) == info["solver"]["gz"], "solver archive")
    solver = gzip.decompress(tar)
    require(digest(solver) == info["solver"]["raw"], "solver binary")
    Path("cosmic-box").write_bytes(solver)
    Path("cosmic-box").chmod(0o755)
    n = int(os.environ["RAYON_NUM_THREADS"])
    capacity = len(os.sched_getaffinity(0))
    limit = Path("/sys/fs/cgroup/cpu.max")
    if limit.exists():
        quota, period = limit.read_text().split()
        if quota != "max":
            capacity = min(capacity, max(1, int(quota)//int(period)))
    os.environ["RAYON_NUM_THREADS"] = str(min(n, capacity))
    return dict(binary=digest(solver), requested=n, visible=capacity, threads=min(n, capacity))


def run(side, a):
    argv = ["./cosmic-box", "gas-collapsing", "unused.csv", str(128//side), str(a),
            "0.5", str(BOX), "--dark-ids"]
    start = time.monotonic()
    p = subprocess.run(argv, capture_output=True, text=True)
    elapsed = time.monotonic()-start
    if p.returncode:
        raise RuntimeError(f"driver {p.returncode} {p.stdout[-500:]} {p.stderr[-500:]}")
    return dict(args=argv, seconds=elapsed, stdout=p.stdout.strip(), stderr=p.stderr.strip())


def gas(record, side, mass=None):
    n = side**3
    values = np.frombuffer(record, "<f8", 16*n, 48).reshape(n, 16)
    require(np.isfinite(values).all() and (values[:, 3] > 0).all()
            and (values[:, 15] > 0).all(), "gas state")
    heat = values[:, 7]-.5*(values[:, 4:7]**2).sum(axis=1)/values[:, 3]
    total = float(values[:, 3].sum())
    mass_error = 0. if mass is None else total/mass-1
    volume = float(values[:, 15].sum()/WIDTH**3-1)
    require(heat.min() > 0 and max(abs(mass_error), abs(volume)) < 1e-9, "gas inventory")
    return dict(gas_mass=total, relative_mass_change=mass_error, relative_volume_error=volume,
                min_heat=float(heat.min()), heat=float(heat.sum()), debt=float(values[:, 10].sum()))


def trajectory(side):
    n = side**3
    setup = install()
    initial = Path("opening.bin").read_bytes()
    companion = origin(initial, side)
    opening = gas(initial, side)
    BOX.mkdir()
    (BOX/"motion.txt").write_text("gas-collapsing\n")
    for path in ("a-0.0156.bin", "restart.bin"):
        (BOX/path).write_bytes(initial)
        (BOX/(path+".ids")).write_bytes(companion)
    restore = run(side, INITIAL)
    require("COMPLETE" in restore["stdout"] and "in 0 steps" in restore["stdout"],
            "zero-duration restore")
    for path in ("a-0.0156.bin", "restart.bin"):
        require((BOX/path).read_bytes() == initial and (BOX/(path+".ids")).read_bytes() == companion,
                "changed state after restore")
    report = dict(setup=setup, side=side, opening=opening, opening_digest=digest(initial),
                  opening_ids=digest(companion), restore=restore)
    Path("restore.json").write_text(json.dumps(report, indent=2))
    live = run(side, OUTPUTS[1])
    report.update(live=live)
    Path("driver.json").write_text(json.dumps(report, indent=2))
    rows = (BOX/"history.tsv").read_text().splitlines()
    momentum = max(abs(float(line.split()[9])) for line in rows)
    require(np.isfinite(momentum) and momentum < 1e-6, "momentum")
    report.update(momentum=momentum, history=rows, frames={})
    for index, target in OUTPUTS.items():
        name = f"a-{target:.4f}.bin"
        if not (BOX/name).is_file():
            continue
        raw = (BOX/name).read_bytes()
        ids = (BOX/(name+".ids")).read_bytes()
        a, dm, sequence = tracked(initial, raw, ids, n)
        head = struct.unpack_from("<6d", raw)
        require(a == target and head[1].is_integer() and head[2].is_integer(), "output clock")
        require(np.array_equal(dm[:, 0], np.frombuffer(initial, "<f8", 7*n, 48+128*n)
                               .reshape(n, 7)[:, 0]), "dark masses changed")
        state = export(side, index, a, dm, sequence)
        require((head[1] < 64 and state["rows_moved"] == 0) if index == 0 else
                (head[1] >= 64 and state["rows_moved"] > 0), "scheduled permutation")
        state.update(file=name, state=digest(raw), ids=digest(ids), steps=int(head[1]),
                     repeated=int(head[2]), gas=gas(raw, side, opening["gas_mass"]))
        report["frames"][index] = state
    if 1 in report["frames"]:
        final = report["frames"][1]
        require("COMPLETE" in live["stdout"] and len(report["frames"]) == 2, "trajectory incomplete")
        for suffix, key in [("", "state"), (".ids", "ids")]:
            require(digest((BOX/("restart.bin"+suffix)).read_bytes()) == final[key], "restart mismatch")
        require(digest((BOX/"a-0.0156.bin").read_bytes()) == ORIGINS[side], "opening changed")
        report["restart_equal"] = True
    else:
        report["partial"] = True
    return report


def reference(side, index):
    a, dm, order = read_reference("state.hdf5", side)
    dm[:, 4:7] *= a**1.5
    return export(side, index, a, dm, order)


if __name__ == "__main__":
    kind, *args = sys.argv[1:]
    result = {"native": trajectory, "reference": reference}[kind](*map(int, args))
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
