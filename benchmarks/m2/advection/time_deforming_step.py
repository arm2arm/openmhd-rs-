"""Measure a frozen 32-cubed moving-mesh epoch and native step on REANA."""

import gzip
import hashlib
import json
import math
import os
import platform
import signal
import subprocess
from pathlib import Path
from time import perf_counter

import numpy as np
import scipy

from m2b_o02 import analytical
from m2c_one_box import FLOW, check, epoch, native_step_report, send, shear_velocity
from m2c_shared_face_spatial import encode_fields, positions


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    job = json.loads(Path("job.json").read_bytes())
    check(all(digest(Path(p).read_bytes()) == h for p, h in job["inputs"].items()), "original test inputs")
    n, phase, mesh_family = job["n"], job["phase"], job["mesh"]
    check(n == 32 and phase in (.375, .875) and mesh_family == "fresh-a"
          and job["threads"] in (2, 4, 8) and job["profile"] == "low-dissipation-point-v1",
          "registered timing fixture")
    binary = gzip.decompress(Path("backend.gz").read_bytes())
    check(digest(binary) == job["binary"], "original native binary")
    exe = Path("field-transport")
    exe.write_bytes(binary)
    exe.chmod(0o700)
    del binary

    points = positions(n, mesh_family)
    velocity = shear_velocity(points)
    mean = np.zeros(3)

    def geometry(time):
        start = perf_counter()
        mesh, cov, rates, cubic = epoch(points, velocity, "deforming", n, mesh_family, time, reuse_ridges=True)
        check(not cubic, "deforming metric epoch")
        return mesh, cov, rates, perf_counter() - start

    mesh, cov, rates, initial_geometry = geometry(phase)
    a = analytical(mesh["cell"] - phase * FLOW)[0]
    raw = (b"M2CFADV1" + encode_fields(mesh, a, mean, cov)[8:] + FLOW.astype("<f8").tobytes() * 2
           + rates.astype("<f8").tobytes())
    Path("initial.bin").write_bytes(raw)
    initial_sha = digest(raw)
    del raw, mesh, cov, rates, a
    threads = str(job["threads"])

    def command(process, name):
        start = perf_counter()
        response = send(process, name)
        return response, perf_counter() - start

    command_line = [str(exe.resolve()), "initial.bin", "rate.bin", threads, job["profile"]]
    measurements, ready_tokens = {}, []
    with Path("native.stderr").open("x") as log:
        for role in ("rate", "step"):
            start = perf_counter()
            with subprocess.Popen(command_line, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=log, text=True, bufsize=1) as process:
                try:
                    ready = native_step_report(process)
                    initial_native = perf_counter() - start
                    check(len(ready) == 2 and ready[0] == "ready"
                          and math.isfinite(float(ready[1])) and float(ready[1]) > 0, "native timestep bound")
                    ready_tokens.append(ready)
                    if role == "rate":
                        result, elapsed = command(process, "rate")
                        check(result == ["rated", str(n**3)] and process.wait(timeout=30) == 0, "frozen rate bytes")
                        raw = Path("rate.bin").read_bytes()
                        measurements[role] = dict(setup_seconds=initial_native, seconds=elapsed, response=result,
                                                  bytes=len(raw), sha256=digest(raw))
                    else:
                        dt = 0.5 * float(ready[1])
                        endpoint, covariance, rate, build_seconds = geometry(phase + dt)
                        start = perf_counter()
                        encoded = b"M2CFEND1" + encode_fields(endpoint, rate, mean, covariance)[8:]
                        Path("epoch.bin").write_bytes(encoded)
                        encode_seconds = perf_counter() - start
                        result, elapsed = command(process, "end " + format(dt, ".17g"))
                        check(len(result) == 3 and result[0] == "at" and float(result[1]) == dt
                              and math.isfinite(float(result[2])) and float(result[2]) > 0, "one accepted native step")
                        measurements[role] = dict(
                            setup_seconds=initial_native, geometry_seconds=build_seconds, encode_seconds=encode_seconds,
                            native_seconds=elapsed, response=result, input_sha256=digest(encoded),
                            seconds=build_seconds + encode_seconds + elapsed, dt=dt,
                        )
                        process.terminate()
                        check(process.wait(timeout=30) == -signal.SIGTERM, "close timed native worker")
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=30)
    check(ready_tokens[0] == ready_tokens[1], "same measured starting bound")
    cpu_max_path = Path("/sys/fs/cgroup/cpu.max")
    report = dict(schema="openmhd-f01-deforming-step-timing-v1", job=job, initial_sha256=initial_sha,
                  ready=ready_tokens[0], initial_geometry_seconds=initial_geometry, measurements=measurements,
                  runtime=dict(python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                               visible_cpus=len(os.sched_getaffinity(0)),
                               cpu_max=cpu_max_path.read_text().strip() if cpu_max_path.is_file() else None),
                  native_stderr=digest(Path("native.stderr").read_bytes()))
    Path("timing.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
