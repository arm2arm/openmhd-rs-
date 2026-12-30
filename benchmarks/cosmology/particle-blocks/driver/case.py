"""Launch exactly one normal cosmic-box-mpi invocation per REANA job."""

from base64 import b64decode, b64encode
from hashlib import sha256
import json
import lzma
import os
from pathlib import Path
import re
import subprocess
import sys

CASES = {"direct3", "seed2", "resume3", "clock3"}
READS = {"resume3": "seed2", "clock3": "seed2"}
WRITES = CASES - {"clock3"}
ETA = "6e-14"
FOLDER = Path("run")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def inputs(case):
    end = "0.0101" if case == "seed2" else "0.010101"
    flag = "--dark-blocks" if case == "clock3" else "--particle-blocks"
    return ["stars-zero-uv", "--dense", "16", end, "1", str(FOLDER), "0.678", "1e-12", "17",
            "--k08-bh", "0.0101", "4095", "245", flag, ETA, "8"]


def pack():
    # Keep exactly the files required for restart and history comparison.
    files = sorted(FOLDER.glob("*.tsv")) + [FOLDER / "restart.bin"]
    content = {p.name: b64encode(p.read_bytes()).decode() for p in files}
    return lzma.compress(json.dumps(content, sort_keys=True).encode(), preset=3)


def unpack(blob):
    result = {}
    for name, encoded in json.loads(lzma.decompress(blob)).items():
        require(re.fullmatch(r"(?:births-rank-\d+|history|sources|holes)\.tsv|restart\.bin", name),
                "unexpected checkpoint file")
        result[name] = b64decode(encoded, validate=True)
    return result


def files():
    return {p.name: sha256(p.read_bytes()).hexdigest() for p in FOLDER.iterdir()}


def run(case):
    require(case in CASES, case)
    n = int(case[-1])
    if case in READS:
        blob = Path("previous.xz").read_bytes()
        print("INPUT", sha256(blob).hexdigest())
        FOLDER.mkdir()
        for name, value in unpack(blob).items():
            (FOLDER / name).write_bytes(value)
    before = files() if FOLDER.exists() else {}
    subprocess.run(["tar", "xf", "mpi.tar"], check=True)
    lib = Path("lib").resolve()
    os.environ.update(LD_LIBRARY_PATH=f"{lib}:{lib}/mpich", UCX_TLS="self,sysv,tcp")
    command = ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(n),
               "./solver", *inputs(case)]
    print("COMMAND", json.dumps(command), flush=True)
    proc = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = proc.stdout.decode(errors="replace")
    print(text, end="", flush=True)
    if case not in WRITES:
        expected = "different distributed checkpoint settings"
        require(proc.returncode and expected in text, "missing diagnostic for " + case)
        require(before == files(), "failed write")
        print("REFUSED", case, "unchanged")
    else:
        proc.check_returncode()
        pids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
        require(sorted(int(i) for i, _ in pids) == list(range(n)) and
                len({pid for _, pid in pids}) == n, "MPI completion")
        now = files()
        require(now["a-" + inputs(case)[3] + ".bin"] == now["restart.bin"], "snapshot")
        require(not any(p.endswith(".part") for p in now), "unpublished data")
        blob = pack()
        Path("next.xz").write_bytes(blob)
        print("FILES", json.dumps(now, sort_keys=True))
        print("OUTPUT", sha256(blob).hexdigest(), len(blob))
    print("verified", case)


if __name__ == "__main__":
    run(*sys.argv[1:])
