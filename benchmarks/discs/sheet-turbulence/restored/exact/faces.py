"""On REANA locate the first split in a paired native, stepwise replay."""
import ctypes
import math
from pathlib import Path
import struct
import subprocess
import sys
import json

from probe import ORIGINAL, digest, require, runtime


def math_functions(env, sha):
    # The original executable imports GLIBC_2.2.5 symbols. The unversioned
    # hypot can point to a different implementation on recent systems.
    mapping = subprocess.check_output(["ldd", "./solver"], env=env, text=True)
    lib, = [Path(row.split()[2]) for row in mapping.splitlines() if row.strip().startswith("libm.so.6 ")]
    require(digest(lib.read_bytes()) == sha, "unexpected library")
    handle = ctypes.CDLL(str(lib))
    lookup = ctypes.CDLL("libdl.so.2").dlvsym
    lookup.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
    lookup.restype = ctypes.c_void_p

    def symbol(name, count):
        addr = lookup(handle._handle, name, b"GLIBC_2.2.5")
        require(addr, "missing versioned symbol")
        return ctypes.CFUNCTYPE(ctypes.c_double, *([ctypes.c_double] * count))(addr)
    return symbol(b"hypot", 2), symbol(b"expm1", 1)


def radial(hypot, t):
    # Mirror Config::mesh at 512². Record both unrounded inputs and the
    # area as used by the face update, in hexadecimal floating point.
    h = 40. / 512
    phase = 1.5 * t * h / h
    d = (math.ceil(phase) - phase) * h
    require(0 <= d < h, "unexpected phase")
    result = []
    for y, width in ((d, h-d), (d-h, d)):
        if width:
            length = hypot(h, y)
            area = width * length / h
            result.append([y.hex(), length.hex(), area.hex()])
    return result


def trace(mode, g):
    require(mode in ("image", "pinned") and g in ("2", "5/3"), "case")
    env, data = runtime(mode == "pinned")
    require(digest(Path("solver").read_bytes()) == ORIGINAL, "solver")
    hypot, expm1 = math_functions(env, data["math"])
    args = ["./solver", g, "20", "512", "1", "0.25", "0", "16", "run"]
    rows = []
    prev = 0.
    # A zero wall budget writes the first successful step. Restart the
    # resulting checkpoint in the same process environment each time.
    for step in range(1, 33):
        msg = subprocess.check_output(args, env=env, timeout=100, text=True)
        raw = Path("run/restart.bin").read_bytes()
        n, halves, dt, held = struct.unpack("<QQdQ", raw[-32:])
        now, = struct.unpack_from("<d", raw, 112+18*8)
        require(n == step and now > prev and msg.startswith("STOPPED ")
                and raw[80:112].hex() == ORIGINAL and digest(raw[:-64]) == raw[-64:-32].hex(), "step")
        delta = now-prev
        # The first accepted dt is exactly 1/256, with a hold after
        # halving. Limit the geometry reconstruction to this exact interval.
        if delta != 1/256:
            break
        rows.append(dict(step=step, end=now, dt=dt, held=held, halved=halves,
                         cells=digest(raw[-64-512**2*72:-64]), driver=digest(raw[-32:]),
                         cooling=(-expm1(-0.5*delta/1e9)).hex(),
                         stages=[radial(hypot, t) for t in (prev, now, prev+delta*0.5)]))
        prev = now
    data.update(solver=ORIGINAL, args=args, rows=rows)
    print(json.dumps(data, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    trace(*sys.argv[1:])
