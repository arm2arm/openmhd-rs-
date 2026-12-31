"""Run one release test or one comparison with its independent reference on REANA."""
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import time


def digest(raw):
    return sha256(raw).hexdigest()


def run(checksum):
    raw = Path("plan.json").read_bytes()
    if sys.platform != "linux" or digest(raw) != checksum:
        raise ValueError("execution environment or plan")
    plan = json.loads(raw)
    for name, expected in plan["inputs"].items():
        if digest(Path(name).read_bytes()) != expected:
            raise ValueError(name)
    compressed = b"".join(p.read_bytes() for p in sorted(Path(".").glob("binary.*")))
    program = gzip.decompress(compressed)
    if (digest(compressed) != plan["binary"]["gz"] or digest(program) != plan["binary"]["raw"]):
        raise ValueError("binary identity")
    exe = Path("solver")
    exe.write_bytes(program)
    exe.chmod(0o700)
    env = dict(os.environ, RUST_TEST_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               RAYON_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    env.pop("OPENMHD_FG20_FILE", None)
    case = plan["case"]
    args = (["--exact", case["test"], "--nocapture"] if "test" in case
            else [case["mode"], repr(case["a"])])
    start = time.monotonic()
    with Path("log").open("wb") as stream:
        task = sp.run(["./solver", *args], env=env, stdout=stream, stderr=sp.STDOUT)
    log = Path("log").read_bytes()
    if task.returncode:
        raise RuntimeError(log[-1000:].decode())
    result = dict(plan=plan, plan_sha256=checksum, log_sha256=digest(log))
    if "test" in case:
        result["passed"] = ("test "+case["test"]+" ... ok" in log.decode()
                            and "1 passed; 0 failed" in log.decode())
    else:
        from compare import compare
        result.update(compare(case, log.decode()))
        result["passed"] = not result["failures"]
    result["seconds"] = time.monotonic()-start
    Path("result.json").write_text(json.dumps(result, indent=2, sort_keys=True,
                                              allow_nan=False)+"\n")
    print(case, result["passed"], result.get("failures", []), flush=True)


if __name__ == "__main__":
    run(sys.argv[1])
