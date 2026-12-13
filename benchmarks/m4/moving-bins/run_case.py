"""One immutable moving-mesh control per REANA workflow."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time


def digest(b):
    return hashlib.sha256(b).hexdigest()


def unpack(name, dest, expected):
    raw = gzip.decompress(Path(name).read_bytes())
    if digest(raw) != expected:
        raise ValueError(f"{name} different from release")
    dest.write_bytes(raw)


def main():
    job = json.loads(Path("case.json").read_bytes())
    exe = Path("driver").absolute()
    unpack("moving.gz", exe, job["binary_sha256"])
    exe.chmod(0o700)
    lib = Path("math/libm.so.6").absolute()
    lib.parent.mkdir()
    unpack("runtime.gz", lib, job["math_sha256"])
    env = dict(os.environ, LD_LIBRARY_PATH=str(lib.parent),
               RAYON_NUM_THREADS=str(job["threads"]), OMP_NUM_THREADS="1",
               MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    mapping = subprocess.check_output(["ldd", exe], env=env, text=True)
    if str(lib) not in mapping or "not found" in mapping:
        raise ValueError("unverified math library")
    args = [str(job[k]) for k in ("problem", "mode", "n", "end", "count", "chart", "threads")]
    start = time.monotonic()
    run = subprocess.run([exe, *args], env=env, capture_output=True, timeout=3300)
    packed = gzip.compress(run.stdout, mtime=0)
    report = dict(case=job, args=args, seconds=time.monotonic()-start,
                  trace=digest(run.stdout), compressed=digest(packed),
                  status=run.returncode, stderr=run.stderr.decode())
    Path("trace.gz").write_bytes(packed)
    Path("run.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    if run.returncode:
        print(run.stderr.decode(), flush=True)
        run.check_returncode()


if __name__ == "__main__":
    main()
