"""Launch one isolated adaptive transport case and retain its full output."""
import gzip
import hashlib
import json
import os
import resource
from pathlib import Path
import subprocess
import sys
import time

COMMON = ("mixed", "resume", "fixed", "plus", "minus")
CASES = [(mode, 8) for mode in COMMON + ("equal", "off")]
CASES += [("mixed", side) for side in (4, 16)]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run():
    case = json.loads(Path("case.json").read_bytes())
    law = case["law"]
    if law not in ("transport", "balanced"):
        raise ValueError("unregistered gravity law")
    mode, side = case["mode"], case["side"]
    if law == "balanced" and (side != 8 or mode not in COMMON):
        raise ValueError("unregistered stationary comparison")
    if (mode, side) not in CASES or case["runner"] != sha(Path(__file__).read_bytes()):
        raise ValueError("unregistered case or runner")
    if Path("volume.gz").exists():
        data = gzip.decompress(Path("volume.gz").read_bytes())
        if sha(data) != case["binary"]:
            raise ValueError("packed executable")
        with Path("volume").open("xb") as handle:
            handle.write(data)
        Path("volume").chmod(0o700)
    if sha(Path("volume").read_bytes()) != case["binary"]:
        raise ValueError("executable")
    start = time.monotonic()
    env = dict(os.environ, RAYON_NUM_THREADS="4", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    cmd = ["./volume", mode, str(side), law, "4"]
    p = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=1200)
    seconds = time.monotonic() - start
    packed = gzip.compress(p.stdout, compresslevel=5, mtime=0)
    Path("trace.gz").write_bytes(packed)
    Path("stderr.txt").write_bytes(p.stderr or b"no stderr\n")
    receipt = dict(case=case, command=cmd, status=p.returncode, elapsed=seconds,
                   max_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                   trace=sha(p.stdout), compressed=sha(packed), size=len(p.stdout))
    Path("receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False)+"\n")
    if (p.returncode or p.stderr or p.stdout.count(b"FRAME ") != 9
            or p.stdout.count(b"MODEL ") != 9 or p.stdout.count(b"KDK ") != 4
            or p.stdout.count(b"HASH ") != 4):
        sys.stderr.buffer.write(p.stderr[-2000:])
        raise RuntimeError("transport comparison incomplete")


if __name__ == "__main__":
    run()
