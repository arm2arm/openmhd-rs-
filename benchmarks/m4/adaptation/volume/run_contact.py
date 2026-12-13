"""Launch one isolated matched control on the integrated solver release."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

CASES = {
    "centroid": ["contact", "probe-centroid", "8"],
    "volume": ["contact", "probe-volume", "8"],
    "mixed": ["mixed", "8", "volume", "4"],
    "resume": ["resume", "8", "volume", "4"],
    "retained": ["mixed", "4", "retained", "4"],
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run():
    case = json.loads(Path("case.json").read_bytes())
    args = CASES[case["key"]]
    if case["runner"] != sha(Path(__file__).read_bytes()):
        raise ValueError("runner")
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
    env = dict(os.environ, RAYON_NUM_THREADS=args[-1], OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    cmd = ["./volume", *args]
    p = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=1600)
    seconds = time.monotonic() - start
    packed = gzip.compress(p.stdout, compresslevel=5, mtime=0)
    Path("trace.gz").write_bytes(packed)
    Path("stderr.txt").write_bytes(p.stderr or b"no stderr\n")
    receipt = dict(case=case, command=cmd, status=p.returncode, elapsed=seconds,
                   trace=sha(p.stdout), compressed=sha(packed), size=len(p.stdout))
    Path("receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False)+"\n")
    if p.returncode:
        raise RuntimeError("contact comparison failed")
    if args[0] == "contact":
        if not p.stderr or not all(re.fullmatch(rb"at [0-9]+ births=[0-9]+ deaths=[0-9]+", line)
                                   for line in p.stderr.splitlines()):
            raise RuntimeError("unexpected contact diagnostics")
        if p.stdout.count(b"END_VOLUME") != 3 or b"RESTART " not in p.stdout:
            raise RuntimeError("incomplete contact")
    elif p.stderr or p.stdout.count(b"HASH ") != 4:
        raise RuntimeError("incomplete comparison")


if __name__ == "__main__":
    run()
