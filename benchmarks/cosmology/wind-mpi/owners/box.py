"""Run one combined driver job. Stage the unchanged wind.py and case.py companions."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from case import FOLDER, files, pack, require
import wind

READS = {"resume8", "stale8"}
SMALL = {"direct8"} | READS
LARGE = {"large4", "large8"}
CASES = SMALL | LARGE
WRITES = CASES - {"stale8"}


def command(key):
    args = wind.command("launch4")
    args[args.index("-n") + 1] = key[-1]
    if key in LARGE:
        args[args.index("--dense") + 1] = "32"
    return args


def run(key):
    require(key in CASES, "unknown case")
    if key in READS:
        blob = Path("previous.xz").read_bytes()
        print("INPUT", sha256(blob).hexdigest())
        FOLDER.mkdir()
        for name, value in wind.unpack(blob).items():
            (FOLDER / name).write_bytes(value)
        if key == "stale8":
            ledger = FOLDER / "winds.tsv"
            raw = ledger.read_bytes()
            require(raw.endswith(b"\n"), "original ledger")
            ledger.write_bytes(raw[:-1])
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
    if key not in WRITES:
        require(proc.returncode and "invalid MPI source history" in text, "missing refusal")
        after = files()
        print("AFTER", json.dumps(after, sort_keys=True))
        require(before == after, "incomplete ledger changed files")
        print("REFUSED", key, "unchanged")
    else:
        proc.check_returncode()
        n = int(key[-1])
        pids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
        require(sorted(int(i) for i, _ in pids) == list(range(n)) and
                len({pid for _, pid in pids}) == n, "MPI process set")
        now = files()
        end = "0.010101"
        require(now[f"a-{end}.bin"] == now["restart.bin"], "snapshot")
        require(not any(p.endswith(".part") for p in now), "unpublished data")
        blob = pack()
        Path("next.xz").write_bytes(blob)
        print("FILES", json.dumps(now, sort_keys=True))
        print("OUTPUT", sha256(blob).hexdigest(), len(blob))
    print("verified", key)


if __name__ == "__main__":
    run(*sys.argv[1:])
