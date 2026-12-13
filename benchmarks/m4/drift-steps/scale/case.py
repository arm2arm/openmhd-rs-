"""Bounded restart test on the registered Drift binary."""
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import time

import natural


def require(ok, label):
    if not ok:
        raise ValueError(label)


def values(words):
    x = [struct.unpack(">d", bytes.fromhex(w.decode()))[0] for w in words]
    require(all(map(math.isfinite, x)), "nonfinite")
    return x


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for piece in iter(lambda: stream.read(1024**2), b""):
            h.update(piece)
    return h.hexdigest()


def worker():
    config = json.loads(Path("case.json").read_bytes())
    require(digest("driver") == config["binary_sha256"] and
            digest("lib/libm.so.6") == config["math_sha256"], "binary identity")
    threads = int(os.environ["SLURM_CPUS_PER_TASK"])
    require(threads == 32 and len(os.sched_getaffinity(0)) >= threads, "worker allocation")
    env = dict(os.environ, LD_LIBRARY_PATH=str(Path("lib").absolute()),
               RAYON_NUM_THREADS=str(threads), OPENMHD_M4_TIMING="1")
    mapped = subprocess.check_output(["ldd", "./driver"], env=env, text=True)
    require(str(Path("lib/libm.so.6").absolute()) in mapped and "not found" not in mapped, "math")
    frame = config["frame"]
    calls = []

    def step(action, count, *files):
        args = ["./driver", "--projected-initial-v1", "--cartesian-drift-hlld-v1",
                "--mhd-local-steps-v1", action, "periodic-orszag-tang-v1", "64",
                str(threads), frame, "1.0", "384", str(count), *files]
        start = time.monotonic()
        trace, err = Path(files[-1]+".trace"), Path(files[-1]+".log")
        with trace.open("xb") as out, err.open("xb") as log:
            result = subprocess.run(args, stdout=out, stderr=log, env=env, timeout=800)
        elapsed = time.monotonic() - start
        result.check_returncode()
        timing = [float(l.split()[1]) for l in err.read_text().splitlines() if l.startswith("M4_TIMING ")]
        require(len(timing)==1 and 0 < timing[0] <= elapsed, "timer")
        calls.append(dict(args=args, wall_seconds=elapsed, solver_seconds=timing[0],
                          trace=digest(trace), checkpoint=digest(files[-1]),
                          checkpoint_bytes=Path(files[-1]).stat().st_size))
        print(frame, files[-1], elapsed, flush=True)
        return trace.read_bytes()

    complete = step("segment", 16, "direct")
    lines = [line.split() for line in complete.splitlines()]
    require(lines[0] == [b"openmhd-c03-drift-local-steps-v1", b"periodic-orszag-tang-v1",
                         b"64", b"32", frame.encode(), b"384", b"-", b"0"], "chart")
    require(lines[1][0] == b"LOCAL_MODEL" and values(lines[1][1:3]) == [1., 1/384], "model")
    rows = lines[2:]
    require(len(rows) == 16 and int(rows[1][16]) > 0, "missing pending event")
    end = values(rows[-1][17:18])[0]
    metrics = natural.audit(rows, 64**3, 1/384, end, values, require)
    minima, budget, residual, commits, posts, mixed, samples, solves, projections, info = metrics
    require(min(minima) > 0 and budget <= 1e-10 and residual <= 1e-9
            and info["mixed_intervals"] >= 2, "staging gate")
    prefix = step("segment", 2, "partial")
    require(prefix == b"".join(complete.splitlines(keepends=True)[:4]), "pending prefix")
    suffix = step("resume", 14, "partial", "resumed")
    require(complete == prefix + suffix and calls[0]["checkpoint"] == calls[2]["checkpoint"],
            "restart differs")
    subprocess.run(["cmp", "direct", "resumed"], check=True)
    result = dict(config=config, commands=calls, time=end, minimum_density=minima[0],
                  minimum_pressure=minima[1], max_budget=budget, max_projection=residual,
                  commits=commits, posts=posts, mixed=mixed, samples=samples, solves=solves,
                  projections=projections, pending_after_2=int(rows[1][16]), events=16,
                  restart_equal=True, projection_hours=calls[0]["solver_seconds"]/end/3600,
                  **info)
    Path("result.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    worker()
