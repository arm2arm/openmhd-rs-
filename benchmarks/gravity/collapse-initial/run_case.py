"""One REANA static projection and its independent continuum reduction."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

from check import compare


def unpack(name, destination, expected):
    data = gzip.decompress(Path(name).read_bytes())
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"{name} digest differs from the preflight")
    destination.write_bytes(data)


def main():
    job = json.loads(Path("case.json").read_bytes())
    binary = Path("sphere").absolute()
    unpack("sphere.gz", binary, job["binary_sha256"])
    binary.chmod(0o700)
    lib = Path("math/libm.so.6").absolute()
    lib.parent.mkdir()
    unpack("runtime.gz", lib, job["math_sha256"])
    env = dict(os.environ, LD_LIBRARY_PATH=str(lib.parent), RAYON_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    mapping = subprocess.check_output(["ldd", binary], env=env, text=True)
    if str(lib) not in mapping or "not found" in mapping:
        raise ValueError("unverified runtime mapping")
    start = time.monotonic()
    raw = subprocess.check_output([binary, str(job["n"]), str(job["eps"])], env=env)
    Path("initial.txt").write_bytes(raw)
    result = compare(raw.decode(), job["n"], job["eps"])
    report = dict(case=job, elapsed=time.monotonic()-start,
                  raw=hashlib.sha256(raw).hexdigest(), result=result)
    Path("run.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print("static comparison", result["checks"], flush=True)


if __name__ == "__main__":
    main()
