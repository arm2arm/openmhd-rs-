"""One repeat or one leg of a 32³ MPI restart."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import box
from case import FOLDER, files, pack, require
from wind import unpack

DIRECT = {"second4", "second8", "third4", "third8"}
CASES = DIRECT | {"seed4", "resume8"}


def command(key):
    args = box.command("large" + key[-1])
    if key == "seed4":
        args[args.index("0.010101")] = "0.0101"
    return args


def run(key):
    require(key in CASES, "unknown repeat")
    if key == "resume8":
        blob = Path("previous.xz").read_bytes()
        print("INPUT", sha256(blob).hexdigest())
        FOLDER.mkdir()
        for name, value in unpack(blob).items():
            (FOLDER / name).write_bytes(value)
    before = files() if FOLDER.exists() else {}
    print("AFFINITY", len(os.sched_getaffinity(0)))
    print("BEFORE", json.dumps(before, sort_keys=True))
    subprocess.run(["tar", "xf", "mpi.tar"], check=True)
    lib = Path("lib").resolve()
    os.environ.update(LD_LIBRARY_PATH=f"{lib}:{lib}/mpich", UCX_TLS="self,sysv,tcp")
    print("COMMAND", json.dumps(command(key)), flush=True)
    proc = subprocess.run(command(key), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = proc.stdout.decode(errors="replace")
    print(text, end="", flush=True)
    proc.check_returncode()
    n = int(key[-1])
    pids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
    require(sorted(int(i) for i, _ in pids) == list(range(n)) and
            len({pid for _, pid in pids}) == n, "MPI process set")
    now = files()
    end = "0.0101" if key == "seed4" else "0.010101"
    require(now[f"a-{end}.bin"] == now["restart.bin"], "snapshot")
    require(not any(p.endswith(".part") for p in now), "unpublished data")
    blob = pack()
    Path("next.xz").write_bytes(blob)
    print("FILES", json.dumps(now, sort_keys=True))
    print("OUTPUT", sha256(blob).hexdigest(), len(blob))
    print("verified", key)


if __name__ == "__main__":
    run(*sys.argv[1:])
