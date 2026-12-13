"""One serial or MPICH adaptive segment on REANA, including the native restart."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

from mpi_runtime import environment


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition, name):
    if not condition:
        raise ValueError(name)


spec = json.loads(Path("case.json").read_bytes())
exe = Path("driver").absolute()
binary = gzip.decompress(Path("adaptive-mpi.gz").read_bytes())
require(sha(binary) == spec["binary"], "executable hash")
exe.write_bytes(binary)
exe.chmod(0o700)
env = environment("mpienv", dict(os.environ, RAYON_NUM_THREADS="1", OMP_NUM_THREADS="1",
                                 OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1"))
source = "new"
if spec.get("pending"):
    source = "checkpoint"
    pending = gzip.decompress(Path("prefix.gz").read_bytes())
    require(sha(pending) == spec["pending"], "pending checkpoint")
    Path(source).write_bytes(pending)

ranks = spec["ranks"]
cmd = ["mpiexec", "-launcher", "fork", "-n", str(ranks), str(exe), "1"] if ranks else [str(exe), "serial"]
cmd.extend([source, spec["stop"], "result"])
start = time.monotonic()
run = subprocess.run(cmd, env=env, capture_output=True, timeout=3600)
elapsed = time.monotonic()-start
if run.returncode:
    print(run.stderr.decode()[-1500:], flush=True)
    run.check_returncode()
raw = Path("result").read_bytes()
Path("state.gz").write_bytes(gzip.compress(raw, mtime=0))
report = dict(case=spec, seconds=elapsed, checkpoint=sha(raw),
              rows=run.stdout.decode().splitlines(), stderr=run.stderr.decode())
Path("report.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
