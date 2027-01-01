"""One MPICH partition comparison, running inside REANA on the original restart."""
import gzip
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

import mpi_runtime

HEADER = struct.Struct("<3d")
ROW = struct.Struct("<Q23d")
FIELDS = ("pull", "original", "candidate", "site", "mass", "momentum",
          "energy", "tracers", "work", "candidate_work")
WIDTHS = (3, 3, 3, 3, 1, 3, 1, 4, 1, 1)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def install(build):
    require(build["status"] == "finished" and build["mpi"] and
            all(cmd["status"] == 0 for cmd in build["commands"]), "failed build")
    require(digest(Path("solver.gz")) == build["solver"]["gz"], "archive")
    exe = Path("transport-work-mpi").absolute()
    exe.write_bytes(gzip.decompress(Path("solver.gz").read_bytes()))
    exe.chmod(0o700)
    require(digest(exe) == build["solver"]["raw"], "binary")
    env = dict(os.environ, RAYON_NUM_THREADS="1", OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", UCX_TLS="self,sysv,tcp")
    root = Path("mpi").absolute()
    env = mpi_runtime.environment(root, env, wheels=build["wheels"])
    env["LD_LIBRARY_PATH"] = str(root/"lib/mpich")+":"+env["LD_LIBRARY_PATH"]
    return exe, env


def compare(actual, reference):
    if actual == reference:
        return dict(identical=True)
    require(len(actual) == len(reference), "different record count")
    changes = {key: 0 for key in FIELDS}
    first = None
    for i in range(len(actual)//ROW.size):
        start = i*ROW.size+8
        for key, width in zip(FIELDS, WIDTHS):
            end = start+8*width
            if actual[start:end] != reference[start:end]:
                changes[key] += 1
                if first is None:
                    first = [i, key]
            start = end
    return dict(identical=False, changed_cells=changes, first=first)


def measure(layout, ranks, count, previous):
    substep, = previous["substeps"]
    expected = HEADER.pack(previous["last"]["a"], substep["ds"], substep["strength"])
    rows = bytearray()
    owned = []
    factors_match = True
    for rank in range(ranks):
        raw = (layout/f"work-{rank}.bin").read_bytes()
        factors_match &= raw[:HEADER.size] == expected
        data = raw[HEADER.size:]
        require(len(data) > 0 and len(data) % ROW.size == 0, "partial rank file")
        owned.append(len(data)//ROW.size)
        rows.extend(data)
    require(sum(owned) == count, "missing cells")
    totals = [0.0]*6
    changed = 0
    for index, row in enumerate(ROW.iter_unpack(rows)):
        require(row[0] == index and all(map(math.isfinite, row[1:])), "owner or numeric error")
        require(row[13] > 0 and row[17] > 0.5*sum(v*v for v in row[14:17])/row[13],
                "nonpositive mass or heat")
        old, new = row[-2:]
        delta = new-old
        changed += int(delta != 0)
        for k, v in enumerate([old, new, delta, abs(old), abs(new), abs(delta)]):
            totals[k] += v
    require(changed > 0, "empty work signal")
    summary = dict(ranks=ranks, owned=owned, changed=changed, sha256=sha256(rows).hexdigest(),
                   total=totals, factors_match=factors_match, sums_match=totals == previous["total"])
    return summary, rows


def main(side):
    require(side in (32, 64) and len(os.sched_getaffinity(0)) >= 8, "resources")
    build = json.loads(Path("build.json").read_bytes())
    previous = json.loads(Path("step.json").read_bytes())
    require(previous["side"] == side and previous["first"]["a"] == .4, "reference")
    checkpoint = Path("donor/box/restart.bin")
    require(digest(checkpoint) == previous["first"]["state"] and
            digest(Path(str(checkpoint)+".ids")) == previous["first"]["ids"], "restart")
    exe, env = install(build)
    layouts = []
    reference = None
    for ranks in (1, 3, 8):
        folder = Path(f"ranks-{ranks}")
        folder.mkdir()
        cmd = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(ranks),
               str(exe), str(side), str(checkpoint.absolute())]
        start = time.monotonic()
        task = subprocess.run(cmd, env=env, cwd=folder, capture_output=True, timeout=540)
        elapsed = time.monotonic()-start
        (folder/"log").write_bytes(task.stdout+task.stderr)
        if task.returncode:
            print(task.stderr[-1600:].decode(errors="replace"), flush=True)
            raise RuntimeError(f"MPI failure on {ranks} ranks")
        measured, rows = measure(folder, ranks, side**3, previous)
        if reference is None:
            reference = rows
        measured.update(compare(rows, reference), seconds=elapsed, log=digest(folder/"log"))
        layouts.append(measured)
        print(json.dumps(measured), flush=True)
    require(digest(checkpoint) == previous["first"]["state"], "changed checkpoint")
    passed = all(row["identical"] and row["factors_match"] and row["sums_match"] for row in layouts)
    return dict(passed=passed, side=side, checkpoint=digest(checkpoint), binary=digest(exe),
                source=build["revision"], layouts=layouts)


if __name__ == "__main__":
    report = main(int(sys.argv[1]))
    data = (json.dumps(report, allow_nan=False, sort_keys=True, indent=2)+"\n").encode()
    Path("result.json").write_bytes(data)
    print("Verified", sha256(data).hexdigest(), flush=True)
