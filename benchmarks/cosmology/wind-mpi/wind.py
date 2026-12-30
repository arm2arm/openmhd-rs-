"""Launch one wind case. Stage the particle-blocks/driver/case.py packer beside it."""
from base64 import b64decode
from hashlib import sha256
import json
import lzma
import os
from pathlib import Path
import re
import subprocess
import sys

from case import FOLDER, files, inputs as original, pack, require

READS = {"resume3", "mismatch3"}
CASES = {"launch1", "launch2", "launch4", "store1", "store4", "seed2"} | READS
WRITES = CASES - {"mismatch3"}


def loading(key):
    return "2" if key.startswith("store") or key == "mismatch3" else "1e8"


def command(key):
    args = original("seed2" if key == "seed2" else "direct3")
    return ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo", "-n", key[-1],
            "./solver", "--mpi-profile-counted", *args,
            "--wind-fraction", "0.25", "--wind-loading", loading(key)]


def unpack(blob):
    result = {}
    for name, encoded in json.loads(lzma.decompress(blob)).items():
        require(re.fullmatch(r"(?:births-rank-\d+|history|sources|holes|winds)\.tsv|restart\.bin", name),
                "unexpected checkpoint file")
        result[name] = b64decode(encoded, validate=True)
    return result


def run(key):
    require(key in CASES, "unknown case")
    if key in READS:
        blob = Path("previous.xz").read_bytes()
        print("INPUT", sha256(blob).hexdigest())
        FOLDER.mkdir()
        for name, value in unpack(blob).items():
            (FOLDER / name).write_bytes(value)
    before = files() if FOLDER.exists() else {}
    subprocess.run(["tar", "xf", "mpi.tar"], check=True)
    lib = Path("lib").resolve()
    os.environ.update(LD_LIBRARY_PATH=f"{lib}:{lib}/mpich", UCX_TLS="self,sysv,tcp")
    print("COMMAND", json.dumps(command(key)), flush=True)
    proc = subprocess.run(command(key), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = proc.stdout.decode(errors="replace")
    print(text, end="", flush=True)
    if key not in WRITES:
        require(proc.returncode and "different distributed checkpoint settings" in text, "missing refusal")
        require(before == files(), "mismatched reader changed files")
        print("REFUSED", key, "unchanged")
    else:
        proc.check_returncode()
        n = int(key[-1])
        pids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
        require(sorted(int(i) for i, _ in pids) == list(range(n)) and
                len({pid for _, pid in pids}) == n, "MPI process set")
        now = files()
        end = "0.0101" if key == "seed2" else "0.010101"
        require(now[f"a-{end}.bin"] == now["restart.bin"], "snapshot")
        require(not any(p.endswith(".part") for p in now), "unpublished data")
        blob = pack()
        Path("next.xz").write_bytes(blob)
        print("FILES", json.dumps(now, sort_keys=True))
        print("OUTPUT", sha256(blob).hexdigest(), len(blob))
    print("verified", key)


if __name__ == "__main__":
    run(*sys.argv[1:])
