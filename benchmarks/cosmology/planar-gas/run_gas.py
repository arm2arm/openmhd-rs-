"""One independent coupled planar workflow on REANA."""
import gzip
import json
import os
from pathlib import Path
import subprocess
import time

from run_case import epochs, initial, sha

CASES = {
    "uniform": (16, "adaptive", 0.02, "uniform"),
    "wave": (32, "adaptive", 0.02, "linear"),
    "pilot": (32, "adaptive", 0.02, "fine"),
    "adaptive": (64, "adaptive", 0.02, "fine"),
    "fixed": (64, "lloyd", 0.02, "fine"),
    "half": (64, "adaptive", 0.01, "fine"),
}


def compress(name, source):
    data = source.read_bytes() if source.exists() else b""
    packed = gzip.compress(data, compresslevel=3, mtime=0)
    Path(name).write_bytes(packed)
    return dict(raw=sha(data), packed=sha(packed), size=len(data))


def main():
    spec = json.loads(Path("case.json").read_bytes())
    binary = gzip.decompress(Path("gas.gz").read_bytes())
    if (sha(binary) != spec["binary"] or sha(Path(__file__).read_bytes()) != spec["script"]
            or sha(Path("run_case.py").read_bytes()) != spec["ic_script"]):
        raise ValueError("unrecognized planar binary, initial conditions or driver")
    n, profile, cap, seed = CASES[spec["case"]]
    init = initial(seed, n)
    Path("epochs.txt").write_text("".join(f"{a:.17e}\n" for a in epochs()))
    Path("gas").write_bytes(binary)
    Path("gas").chmod(0o755)
    cmd = ["./gas", "--threads", str(spec["threads"]), profile, str(n), str(cap),
           "initial.csv", "epochs.txt"]
    env = dict(os.environ, RAYON_NUM_THREADS=str(spec["threads"]), OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    start = time.monotonic()
    with Path("trace.txt").open("wb") as stream:
        result = subprocess.run(cmd, stdout=stream, stderr=subprocess.STDOUT,
                                timeout=9900, env=env)
    report = dict(spec=spec, args=cmd, seconds=time.monotonic()-start, initial=init,
                  initial_sha256=sha(Path("initial.csv").read_bytes()), status=result.returncode,
                  trace=sha(Path("trace.txt").read_bytes()),
                  ledger=compress("steps.gz", Path("steps.csv")),
                  frames=compress("frames.gz", Path("frames.bin")))
    Path("run.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    result.check_returncode()


if __name__ == "__main__":
    main()
