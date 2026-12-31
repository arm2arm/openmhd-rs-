"""Run one dense counted or single-pass job with the parent MPI case files."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

import box
from case import FOLDER, files, pack, require
import wind

SMALL = {"smallbase8", "smallonce8"}
LARGE = {"bigbase4", "bigbase8", "bigonce4", "bigonce8", "resume8"}


def policy(key):
    return "Counted" if "base" in key else "CountedSinglePass"


def command(key):
    require(key in SMALL | LARGE, "unknown run")
    cmd = box.command("direct8" if key in SMALL else "large"+key[-1])
    if policy(key) == "CountedSinglePass":
        cmd[cmd.index("--mpi-profile-counted")] = "--mpi-profile-single-pass"
    return cmd


def run(key):
    cmd = command(key)
    if key == "resume8":
        previous = Path("previous.xz").read_bytes()
        print("INPUT", sha256(previous).hexdigest())
        FOLDER.mkdir()
        for name, value in wind.unpack(previous).items():
            (FOLDER/name).write_bytes(value)
    print("AFFINITY", len(os.sched_getaffinity(0)))
    print("BEFORE", json.dumps(files() if FOLDER.exists() else {}, sort_keys=True))
    subprocess.run(["tar", "xf", "mpi.tar"], check=True)
    lib = Path("lib").resolve()
    os.environ.update(LD_LIBRARY_PATH=f"{lib}:{lib}/mpich", UCX_TLS="self,sysv,tcp")
    print("COMMAND", json.dumps(cmd), flush=True)
    subprocess.run(cmd, check=True, stderr=subprocess.STDOUT)
    now = files()
    require(now["a-0.010101.bin"] == now["restart.bin"], "snapshot mismatch")
    require(not any(p.endswith(".part") for p in now), "unpublished data")
    blob = pack()
    Path("next.xz").write_bytes(blob)
    print("FILES", json.dumps(now, sort_keys=True))
    print("OUTPUT", sha256(blob).hexdigest(), len(blob))
    print("verified", key)


if __name__ == "__main__":
    run(*sys.argv[1:])
