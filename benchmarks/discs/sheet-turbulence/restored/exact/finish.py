"""On REANA extend the 32-step diagnostic through the first adaptive output."""
from pathlib import Path
import json
import struct
import subprocess
import sys

from probe import ORIGINAL, digest, require, runtime
from faces import math_functions, radial


def trace(mode, g):
    require(mode in ("image", "pinned") and g in ("2", "5/3"), "case")
    env, data = runtime(mode == "pinned")
    require(digest(Path("solver").read_bytes()) == ORIGINAL, "solver")
    hypot, expm1 = math_functions(env, data["math"])
    args = ["./solver", g, "20", "512", "1", "0.25", "0", "16", "run"]
    rows = []
    prev, dt, halved = 0., 1/64, 0
    for step in range(1, 101):
        msg = subprocess.check_output(args, env=env, timeout=100, text=True)
        raw = Path("run/restart.bin").read_bytes()
        n, halves, next_dt, held = struct.unpack("<QQdQ", raw[-32:])
        now, = struct.unpack_from("<d", raw, 112+18*8)
        require(n == step and now > prev and msg.startswith("STOPPED ")
                and raw[80:112].hex() == ORIGINAL and digest(raw[:-64]) == raw[-64:-32].hex(), "step")
        # Mirror next_step and the number of rejected trials. Subtracting
        # two absolute times would lose the low bits of the accepted dt.
        left = 0.25 - prev
        trial = left if left <= dt else min(dt, 0.5 * left)
        require(0 <= halves - halved <= 13, "retry counter")
        delta = trial / (2 ** (halves - halved))
        require(prev + delta == now, "reconstructed time")
        rows.append(dict(step=step, end=now, dt=next_dt, held=held, halved=halves,
                         cells=digest(raw[-64-512**2*72:-64]), driver=digest(raw[-32:]),
                         cooling=(-expm1(-0.5*delta/1e9)).hex(),
                         stages=[radial(hypot, t) for t in (prev, now, prev+delta*0.5)]))
        if now == 0.25:
            break
        prev, dt, halved = now, next_dt, halves
    require(now == 0.25, "missing final output")
    data.update(solver=ORIGINAL, args=args, rows=rows)
    print(json.dumps(data, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    trace(*sys.argv[1:])
