"""One REANA workflow per problem, motion law and axial resolution."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unpack(name, destination, expected):
    content = gzip.decompress(Path(name).read_bytes())
    if digest(content) != expected:
        raise ValueError(f"{name} digest differs from the checked build")
    destination.write_bytes(content)


def main():
    job = json.loads(Path("case.json").read_bytes())
    binary = Path("planes").absolute()
    unpack("planes.gz", binary, job["binary_sha256"])
    binary.chmod(0o700)
    lib = Path("math/libm.so.6").absolute()
    lib.parent.mkdir()
    unpack("runtime.gz", lib, job["math_sha256"])
    threads = str(job["threads"])
    env = dict(os.environ, LD_LIBRARY_PATH=str(lib.parent), RAYON_NUM_THREADS=threads,
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    mapping = subprocess.check_output(["ldd", binary], env=env, text=True)
    if str(lib) not in mapping or "not found" in mapping:
        raise ValueError("unverified runtime mapping")
    args = [job["problem"], str(job["n"]), job["motion"], threads]
    start = time.monotonic()
    with Path("cells.txt").open("xb") as data:
        status = subprocess.run([binary, *args], env=env, stdout=data, stderr=subprocess.PIPE)
    elapsed = time.monotonic() - start
    raw = Path("cells.txt").read_bytes()
    packed = gzip.compress(raw, mtime=0)
    Path("cells.gz").write_bytes(packed)
    report = dict(case=job, elapsed=elapsed, rows=len(raw.splitlines()),
                  status=status.returncode, stderr=status.stderr.decode(),
                  raw=digest(raw), compressed=digest(packed))
    Path("run.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report, flush=True)
    status.check_returncode()


if __name__ == "__main__":
    main()
