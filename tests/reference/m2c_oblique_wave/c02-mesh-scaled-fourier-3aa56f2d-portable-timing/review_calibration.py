"""Replay the accepted clocks and the registered resource forecast."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import sys


def require(condition, label):
    if not condition:
        raise ValueError(label)


def number(word):
    return struct.unpack(">d", bytes.fromhex(word.decode("ascii")))[0]


def pin(path):
    body = path.read_bytes()
    return dict(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())


output, plan_path = map(Path, sys.argv[1:])
plan = json.loads(plan_path.read_bytes())
require((output / "native-returncode.txt").read_text().strip() == "0",
        "successful native calibration")
native = output / "native.stdout"
rows = native.read_bytes().splitlines()
steps, startup, cap, cells = 16, 4, 1024, 64**3
require(len(rows) == 3 + steps * 4
        and rows[0] == b"m2c-oblique-compact-mesh-scaled-residual-calibration-v1 Standing 262144 786432 8 1024 16",
        "frozen wave, mesh, cap, thread count and output record inventory")
require(rows[-1].startswith(b"CHECKPOINT_SHA256 "), "sealed final checkpoint")
require(re.fullmatch(rb"[0-9a-f]{64}", rows[-1].split()[1]) is not None, "checkpoint digest")
time0 = rows[1].split()
require(time0[:2] == [b"TIMING", b"0"] and len(time0) == 3, "setup timing")
times = [number(time0[2])]
iterations = []
stage_rows = []
now = 0.
end = 1. / math.sqrt(14.)
max_residual = 0.
for i in range(1, steps + 1):
    index = str(i).encode("ascii")
    offset = 2 + 4*(i - 1)
    measured = rows[offset].split()
    require(len(measured) == 3 and measured[:2] == [b"TIMING", index],
            "one timing for each accepted step")
    times.append(number(measured[2]))
    next_time = None
    for line, role in zip(rows[offset+1:offset+3], (b"predictor", b"corrector")):
        values = line.split()
        require(len(values) == 16 and values[:4] == [b"STEP", index, role, str(3*cells).encode()],
                "one accepted stage per role with full face inventory")
        count = int(values[4])
        t0, t1, dt, cfl, residual, gcl, rho, pressure, *mean = map(number, values[5:])
        require(count >= 0 and t0 == now and t1 == now + dt and now < t1 < end
                and dt == min(cfl, end/cap, end-now)
                and (next_time is None or t1 == next_time)
                and 0 <= residual <= 1e-9 and 0 <= gcl <= 1e-12
                and min(rho, pressure) > 0.
                and max(abs(b - k/math.sqrt(14.)) for k, b in enumerate(mean, 1)) <= 1e-9,
                "analytic clock, positive stages, sparse residual, GCL and mean field")
        iterations.append(count)
        max_residual = max(max_residual, residual)
        stage_rows.append(line)
        next_time = t1
    require(rows[offset+3] == b"FACE_RECONSTRUCTION " + index + b" 0 0",
            "zero face reconstruction fallbacks")
    stage_rows.append(rows[offset+3])
    now = next_time
require(all(math.isfinite(seconds) and seconds > 0. for seconds in times),
        "finite positive timings")
timing = json.loads((output / "timing.json").read_bytes())
peak = timing["peak_rss_kib"]
elapsed = timing["elapsed_seconds"]
require(timing["returncode"] == 0 and type(peak) is int and peak > 0
        and math.isfinite(elapsed) and elapsed > 0, "valid native resource receipt")
forecast = math.fsum(times[:startup+1]) + max(times[startup+1:]) * (cap + 1 - startup)
fit = forecast < 43200 and 0 < peak < 32*1024**2
result = {
    "schema": "openmhd-c02-mesh-scaled-fourier-calibration-v1",
    "job_id": os.environ["SLURM_JOB_ID"],
    "source": plan["source"],
    "inputs": pin(plan_path.parent / "inputs.sha256"),
    "program": plan["program"],
    "baseline": plan["baseline"],
    "native": pin(native),
    "resource_fit": fit,
    "projected_seconds": forecast,
    "peak_rss_kib": peak,
    "native_elapsed_seconds": elapsed,
    "seconds_by_step": times,
    "completed_steps": steps,
    "last_time": now,
    "maximum_solve_residual": max_residual,
    "cg_iterations": {"count": len(iterations), "sum": sum(iterations), "maximum": max(iterations)},
    "checkpoint_sha256": rows[-1].split()[1].decode(),
    "stage_sha256": hashlib.sha256(b"\n".join(stage_rows)).hexdigest(),
    "whole_C02": False,
}
with (output / "calibration.json").open("x") as stream:
    json.dump(result, stream, sort_keys=True, indent=2, allow_nan=False)
    stream.write("\n")
print("64-cubed calibration", fit, "projected seconds", forecast, "CG iterations", sum(iterations))
