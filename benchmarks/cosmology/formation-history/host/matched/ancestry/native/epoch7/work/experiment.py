"""One diagnostic C2 box, with transport work suppressed in the temporary binary."""
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

from budget import check
from cosmic_groups import require
from lineage import INITIAL, tracked
from match import load
from opening import digest, read
from origin import SOURCE, origin
from radial import RADII, centre, combine, inventory, shared
from suppress import ALTERED, ORIGINAL


def install():
    info = read("build.json")
    require(info["gravity_test"] == dict(original=ORIGINAL, diagnostic=ALTERED,
                                          function="Universe::flow")
            and info["revision"] == SOURCE and info["status"] == "finished"
            and all(c["status"] == 0 for c in info["commands"]), "wrong diagnostic")
    archive = Path("solver.gz").read_bytes()
    require(digest(archive) == info["solver"]["gz"], "archive")
    binary = gzip.decompress(archive)
    require(digest(binary) == info["solver"]["raw"], "solver")
    Path("cosmic-box").write_bytes(binary)
    Path("cosmic-box").chmod(0o700)
    require(os.environ["RAYON_NUM_THREADS"] == "16" and len(os.sched_getaffinity(0)) >= 16,
            "Rayon allocation")
    return digest(binary)


def invoke(side, end):
    argv = ["./cosmic-box", "gas-collapsing", "unused.csv", str(128//side), str(end),
            "2.5", "box", "--dark-ids"]
    start = time.monotonic()
    p = subprocess.run(argv, capture_output=True, text=True)
    elapsed = time.monotonic()-start
    print(p.stdout[-256:], p.stderr[-256:], flush=True)
    require(p.returncode == 0 and "COMPLETE" in p.stdout and "STOPPED" not in p.stdout,
            "incomplete, keep restart for inspection")
    return dict(argv=argv, stdout=p.stdout.strip(), seconds=elapsed)


def run(side):
    box = Path("box")
    box.mkdir()
    (box/"history.tsv").touch()
    raw = Path("opening.bin").read_bytes()
    ids = origin(raw, side)
    (box/"motion.txt").write_text("gas-collapsing\n")
    for name in ("a-0.0156.bin", "restart.bin"):
        (box/name).write_bytes(raw)
        (box/(name+".ids")).write_bytes(ids)
    before = {p.name: digest(p.read_bytes()) for p in box.iterdir()}
    calls = [invoke(side, INITIAL)]
    require(before == {p.name: digest(p.read_bytes()) for p in box.iterdir()},
            "changing zero-duration restart")
    calls.append(invoke(side, 1/11))
    early = check(Path("."), side, epochs=(1/21, 1/11))
    calls.append(invoke(side, .4))
    final = check(Path("."), side)
    require(final["history"][:len(early["history"])] == early["history"], "changed prefix")
    return dict(calls=calls, early=early, final=final)


def profiles(side):
    frame = Path("box/a-0.4000.bin")
    raw = frame.read_bytes()
    n = side**3
    a, dm, _ = tracked(Path("opening.bin").read_bytes(), raw, Path(str(frame)+".ids").read_bytes(), n)
    require(a == .4, "epoch")
    gas = np.frombuffer(raw, "<f8", 16*n, 48).reshape(n, 16)
    mass = gas[:, 3]
    heat = (gas[:, 7]-.5*(gas[:, 4:7]**2).sum(axis=1)/mass)/a**2
    require((heat > 0).all(), "gas heat")
    measure = inventory(gas[:, 12:15], dict(gas=mass, thermal=heat, debt=gas[:, 10]/a**2))
    dark = inventory(dm[:, 1:4], dict(dark=dm[:, 0]))
    labels = [load(c, side)[1] for c in ("native", "ref")]
    fixed = read("fixed.json")
    require(fixed["side"] == side and fixed["code"] == "native" and
            fixed["radii"] == list(RADII) and len(fixed["groups"]) == 8, "baseline")
    rows = []
    for group in fixed["groups"]:
        i, j = group["native"]-n-1, group["ref"]-n-1
        members = shared(*labels, i, j)
        checksum = digest((members+n+1).astype("<u4").tobytes())
        require(checksum == group["id_sha256"] and len(members) == group["shared"], "cohort")
        point = centre(dm[members, 1:4])
        rows.append(dict(native=group["native"], ref=group["ref"], id_sha256=checksum,
                         centre=point.tolist(), profile=combine(measure(point, a), dark(point, a))))
    return rows


if __name__ == "__main__":
    side = int(sys.argv[1])
    require(side in (32, 64), "resolution")
    binary = install()
    report = run(side)
    # Save the trajectory receipt before the independent sphere calculation.
    report.update(binary=binary, side=side, radii=RADII)
    Path("measurements.json").write_text(json.dumps(report, allow_nan=False))
    result = dict(report, groups=profiles(side))
    blob = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(blob)
    print("Verified", digest(blob))
