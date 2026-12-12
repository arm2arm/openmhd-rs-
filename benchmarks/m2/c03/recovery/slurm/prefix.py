"""Measure thread layouts by comparing to the same executable and native REANA output."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(exe, threads):
    data = json.loads(Path("../reference.json").read_bytes())
    original, = data["commands"]
    args = original["args"].copy()
    if not (original["code"] == 0 and args[2] == "segment" and data["prefix"] == 32
            and args[5] == str(data["threads"]) and int(args[-2]) == 32
            and digest(exe) == data["binary_sha256"]
            and digest(Path("/lib64/libm.so.6")) == data["libm"]):
        raise ValueError("unexpected driver, library or reference command")
    reference = gzip.decompress(Path("../reference.gz").read_bytes())
    if hashlib.sha256(reference).hexdigest() != original["stdout"]:
        raise ValueError("altered REANA prefix")
    header, rest = reference.split(b"\n", 1)
    words = header.split()
    if words[3] != args[5].encode() or rest.count(b"\nSTAGE ") != 64:
        raise ValueError("unrecognized prefix")
    words[3] = threads.encode()
    args[5] = threads
    begin = time.monotonic()
    run = subprocess.run([exe, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    elapsed = time.monotonic() - begin
    Path("native.txt").write_bytes(run.stdout)
    Path("receipt.txt").write_bytes(run.stderr)
    if run.stdout != b" ".join(words) + b"\n" + rest or run.stderr.decode() != original["stderr"]:
        raise ValueError("native output or checkpoint changed across team sizes")
    checkpoint = digest(Path(args[-1]))
    if checkpoint != run.stderr.split()[-2].decode():
        raise ValueError("checkpoint failed digest check")
    report = dict(job=os.environ["SLURM_JOB_ID"], node=os.environ["SLURMD_NODENAME"],
                  source=data["source"], driver=digest(exe), reference=original["stdout"], args=args,
                  seconds=elapsed, checkpoint=checkpoint, native=digest(Path("native.txt")),
                  identical_except_thread_count=True)
    Path("result.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    measure(Path(sys.argv[1]), sys.argv[2])
