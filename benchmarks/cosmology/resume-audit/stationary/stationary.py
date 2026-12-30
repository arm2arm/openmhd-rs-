"""One real driver invocation per job. Stage the shared particle-blocks/driver/case.py."""
from hashlib import sha256
import json
from math import isfinite, pi
import os
from pathlib import Path
import re
import subprocess
import sys

from case import FOLDER, files, pack, require, unpack

READERS = {"resume2", "nan2", "inf2"}
CASES = {"seed1"} | READERS


def catalogue():
    side = 128
    mass = 3 * 0.308 * 100**2 * 50**3 / (8 * pi * 43.0187083681447) / side**3
    coords = [str(50 * i / side) for i in range(side)]
    path = Path("particles.csv")
    with path.open("w") as out:
        out.write("id,mass,x,y,z,u,v,w\n")
        i = 0
        for x in coords:
            for y in coords:
                for z in coords:
                    i += 1
                    out.write(f"{i},{mass},{x},{y},{z},0,0,0\n")
    print("CATALOGUE", i, sha256(path.read_bytes()).hexdigest())


def command(key):
    end = "0.01562501" if key == "seed1" else "0.01562502"
    return ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo", "-n", key[-1],
            "./solver", "stars-zero-uv", "particles.csv", "8", end, "1",
            str(FOLDER), "0.678", "0.1", "17"]


def prepare(key, raw):
    data = unpack(raw)
    if key in {"nan2", "inf2"}:
        initial, rest = data["history.tsv"].split(b"\n", 1)
        fields = initial.split(b"\t")
        require(float(fields[9]) == 0., "input drift")
        fields[9] = b"NaN" if key == "nan2" else b"inf"
        data["history.tsv"] = b"\t".join(fields) + b"\n" + rest
    return data


def run(key):
    require(key in CASES, "unknown case")
    if key in READERS:
        seed = Path("previous.xz").read_bytes()
        print("INPUT", sha256(seed).hexdigest())
        prepared = prepare(key, seed)
        FOLDER.mkdir()
        for name, value in prepared.items():
            (FOLDER / name).write_bytes(value)
    else:
        catalogue()
        prepared = {}
    before = files() if prepared else {}
    print("BEFORE", json.dumps(before, sort_keys=True))
    subprocess.run(["tar", "xf", "mpi.tar"], check=True)
    lib = Path("lib").resolve()
    os.environ.update(LD_LIBRARY_PATH=f"{lib}:{lib}/mpich", UCX_TLS="self,sysv,tcp")
    print("COMMAND", json.dumps(command(key)), flush=True)
    proc = subprocess.run(command(key), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log = proc.stdout.decode(errors="replace")
    print(log, end="", flush=True)
    print("EXIT", proc.returncode)
    now = files()
    print("AFTER", json.dumps(now, sort_keys=True))
    if key in {"nan2", "inf2"}:
        require(proc.returncode and "nonfinite history field" in log, "missing refusal")
        require(before == now, "changed invalid input")
    else:
        proc.check_returncode()
        n = int(key[-1])
        ids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", log)
        require(sorted(int(i) for i, _ in ids) == list(range(n)) and
                len({pid for _, pid in ids}) == n, "MPI process set")
        data = pack()
        tables = unpack(data)
        history = [list(map(float, s.split())) for s in tables["history.tsv"].splitlines()]
        require([row[1] for row in history] == list(range(n+1)), "steps")
        require(all(len(row) == 13 and all(map(isfinite, row)) for row in history), "box history")
        require(history[0][5] == history[0][9] == 0., "invalid stationary row")
        for name, old in prepared.items():
            if name.endswith(".tsv"):
                require(tables[name].startswith(old), "lost prefix")
        require(len(tables["sources.tsv"].splitlines()) == n + 1, "source history")
        require(now["a-" + command(key)[11] + ".bin"] == now["restart.bin"] !=
                before.get("restart.bin"), "endpoint")
        Path("next.xz").write_bytes(data)
        print("OUTPUT", sha256(data).hexdigest(), len(data))
    print("verified", key)


if __name__ == "__main__":
    run(*sys.argv[1:])
