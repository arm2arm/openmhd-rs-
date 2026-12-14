"""Run one mixed-clock MPI comparison with separate output per rank."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

def sha(data):
    return hashlib.sha256(data).hexdigest()


def child(rank, cmd):
    for fd, extension in ((1, "txt"), (2, "log")):
        with open(f"run-{rank}.{extension}", "xb") as stream:
            os.dup2(stream.fileno(), fd)
    os.execv(cmd[0], cmd)


def arguments(case):
    if case["mode"] == "fault":
        return ["direct", "potential"]
    serial = case["mode"] == "serial"
    wave = case["side"] != 4
    args = ["serial" if serial else str(case["workers"])]
    if wave:
        args.append("--scaling")
    if not serial:
        args.append("--" + case["mode"])
    args.extend(["wave" if wave else "irregular", "switch" if wave else "mixed",
                 "prefix" if case.get("parent") else "new", case["stop"], "native",
                 "forced" if serial else "assembly"])
    if case["side"] == 16:
        args.append("16")
    return args


def run():
    from mpi_runtime import environment
    case = json.loads(Path("case.json").read_bytes())
    unpacked = gzip.decompress(b"".join(Path(f"binary-{i}").read_bytes() for i in range(case["parts"])))
    if sha(unpacked) != case["binary"]:
        raise ValueError("changed driver")
    exe = Path("/tmp/driver")
    exe.write_bytes(unpacked)
    exe.chmod(0o700)
    if case.get("parent"):
        state = gzip.decompress(Path("prefix.gz").read_bytes())
        if sha(state) != case["parent"]:
            raise ValueError("parent mismatch")
        Path("prefix").write_bytes(state)
    env = environment("/tmp/mpienv", dict(os.environ, RAYON_NUM_THREADS="1"))
    ranks = case["ranks"]
    args = [sys.executable, "-B", __file__, str(exe), *arguments(case)]
    if ranks > 1:
        args = ["mpiexec", "-n", str(ranks), *args]
    start = time.monotonic()
    process = subprocess.run(args, env=env, timeout=2200)
    if process.returncode:
        for path in sorted(Path(".").glob("run-*.log")):
            print(path, path.read_text()[-600:], flush=True)
        raise ValueError("driver failed")
    out = dict(case=case, seconds=time.monotonic() - start, ranks=[])
    for rank in range(ranks):
        stdout = Path(f"run-{rank}.txt").read_text().splitlines()
        selected = ("COST ", "POTENTIAL ", "DIVB ", "FITS ", "LINEAR ", "PLAN ", "PHASE ",
                    "openmhd-halo rank="+str(rank)+" stage=moving-potential ")
        stderr = [x for x in Path(f"run-{rank}.log").read_text().splitlines() if x.startswith(selected)]
        out["ranks"].append(dict(trace=stdout, diagnostics=stderr))
    if case["mode"] != "fault":
        state = Path("native").read_bytes()
        out["checkpoint"] = sha(state)
        Path("native.gz").write_bytes(gzip.compress(state, mtime=0))
    Path("receipt.json").write_text(json.dumps(out, allow_nan=False, indent=2)+"\n")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        child(int(os.environ.get("PMI_RANK", "0")), sys.argv[1:])
    else:
        run()
