"""One source-profile job. Stage the unchanged particle-blocks/driver/case.py beside this file."""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import case

CASES = {"plain3", "profile1", "profile2", "profile3", "profile4", "profile8", "resume3"}


def command(key):
    flag = [] if key == "plain3" else ["--mpi-profile"]
    return ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo", "-n", key[-1],
            "./solver", *flag, *case.inputs("direct3")]


def run(key):
    case.require(key in CASES, "unknown profile")
    if key == "resume3":
        blob = Path("previous.xz").read_bytes()
        print("INPUT", sha256(blob).hexdigest())
        case.FOLDER.mkdir()
        for name, value in case.unpack(blob).items():
            (case.FOLDER / name).write_bytes(value)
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
    case.require(sorted(int(i) for i, _ in pids) == list(range(n)) and
                 len({pid for _, pid in pids}) == n, "MPI process set")
    files = case.files()
    case.require(files["a-0.010101.bin"] == files["restart.bin"], "endpoint")
    blob = case.pack()
    Path("next.xz").write_bytes(blob)
    print("FILES", json.dumps(files, sort_keys=True))
    print("OUTPUT", sha256(blob).hexdigest(), len(blob))
    print("verified", key)


if __name__ == "__main__":
    run(*sys.argv[1:])
