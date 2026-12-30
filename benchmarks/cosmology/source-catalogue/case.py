"""Run the registered cold catalogue once, keeping both complete snapshots."""

from base64 import b64decode, b64encode
from hashlib import sha256
import json
import lzma
import os
from pathlib import Path
import re
import subprocess
import sys

CASES = {"cold1", "cold3"}
READS = {}
WRITES = CASES
FOLDER = Path("run")
CSV_SHA = "47bf5ff4615bc96c91deba8f7d54ba794fc0b49187660829ed0c3f8a43969aca"
INITIAL = "a-0.015625.bin"


def require(ok, label):
    if not ok:
        raise ValueError(label)


def inputs(case):
    require(case in CASES, case)
    return ["stars-zero-uv", "particles.csv", "8", "0.016", "1",
            str(FOLDER), "0.678", "0.1", "17"]


def pack():
    files = sorted(FOLDER.glob("*.tsv")) + [FOLDER / INITIAL, FOLDER / "restart.bin"]
    content = {p.name: b64encode(p.read_bytes()).decode() for p in files}
    return lzma.compress(json.dumps(content, sort_keys=True).encode(), preset=3)


def unpack(blob):
    result = {}
    for name, encoded in json.loads(lzma.decompress(blob)).items():
        require(name == INITIAL or re.fullmatch(r"(?:births-rank-\d+|history|sources)\.tsv|restart\.bin", name),
                "unexpected checkpoint file")
        result[name] = b64decode(encoded, validate=True)
    return result


def run(case):
    require(case in CASES, case)
    n = int(case[-1])
    path = Path("particles.csv")
    require(sha256(path.read_bytes()).hexdigest() == CSV_SHA, "cold input")
    print("CATALOGUE_INPUT", CSV_SHA, path.stat().st_size)
    subprocess.run(["tar", "xf", "mpi.tar"], check=True)
    lib = Path("lib").resolve()
    os.environ.update(LD_LIBRARY_PATH=f"{lib}:{lib}/mpich", UCX_TLS="self,sysv,tcp")
    command = ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(n),
               "./solver", *inputs(case)]
    print("COMMAND", json.dumps(command), flush=True)
    proc = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = proc.stdout.decode(errors="replace")
    print(text, end="", flush=True)
    proc.check_returncode()
    pids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
    require(sorted(int(i) for i, _ in pids) == list(range(n)) and
            len({pid for _, pid in pids}) == n, "MPI completion")
    now = {p.name: sha256(p.read_bytes()).hexdigest() for p in FOLDER.iterdir()}
    require(now["a-" + inputs(case)[3] + ".bin"] == now["restart.bin"], "snapshot")
    require(not any(p.endswith(".part") for p in now), "unpublished data")
    blob = pack()
    Path("next.xz").write_bytes(blob)
    print("FILES", json.dumps(now, sort_keys=True))
    print("OUTPUT", sha256(blob).hexdigest(), len(blob))
    print("verified", case)


if __name__ == "__main__":
    run(*sys.argv[1:])
