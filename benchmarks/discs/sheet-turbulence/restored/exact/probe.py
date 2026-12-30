"""On REANA compare native first steps or first rows, varying only solver and libm."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

ORIGINAL = "db89652d614a0250c282c6575c42662562fe3391c7079a1b39d87b6d8a61eb6e"
RESTORED = "9c4b3557854ab098dce2739bd3a9dbb3b8ed05b0f1f97ae308402f7399218eba"
LIBM = "eaf47111e848a75348fff6a2232a1fbac70e262fb342beedcea4b914822ad937"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def runtime(pinned=True):
    env = dict(os.environ, RAYON_NUM_THREADS="16", OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    env.pop("LD_LIBRARY_PATH", None)
    if pinned:
        env["LD_LIBRARY_PATH"] = str(Path.cwd())
    mapping = subprocess.check_output(["ldd", "./solver"], env=env, text=True)
    lib, = [Path(row.split()[2]) for row in mapping.splitlines() if row.strip().startswith("libm.so.6 ")]
    sha = digest(lib.read_bytes())
    require("not found" not in mapping, "unresolved dependencies")
    if pinned:
        require(lib == Path("libm.so.6").absolute() and sha == LIBM, "math library mismatch")
    cores = sorted(os.sched_getaffinity(0))
    require(len(cores) >= 16, "fewer than 16 available CPUs")
    cpu = next(l.split(":", 1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines()
               if l.startswith("model name"))
    return env, dict(math=sha, libc=os.confstr("CS_GNU_LIBC_VERSION"), cpus=cores, cpu=cpu)


def probe(g, mode, when):
    require(mode in ("image", "pinned") and when in ("first", "row"), "probe arguments")
    env, data = runtime(mode == "pinned")
    binary = digest(Path("solver").read_bytes())
    require(binary in (ORIGINAL, RESTORED), "unregistered build")
    args = ["./solver", g, "20", "512", "1", "0.25", "0" if when == "first" else "0.2", "16", "run"]
    log = subprocess.check_output(args, env=env, timeout=900, text=True)
    raw = Path("run/restart.bin").read_bytes()
    offset = 40 + struct.unpack_from("<Q", raw, 32)[0]
    state = raw[-64-512*512*72:-64]
    require(digest(raw[:-64]) == raw[-64:-32].hex() and binary == raw[offset+8:offset+40].hex(),
            "checkpoint envelope or solver")
    require(struct.unpack_from("<Q", raw, len(raw)-64-len(state)-8)[0] == 512**2, "wrong cell count")
    clock, = struct.unpack_from("<d", raw, offset+40+18*8)
    steps, halved, dt, held = struct.unpack("<QQdQ", raw[-32:])
    require((steps == 1 if when == "first" else clock == 0.25), "wrong probe endpoint")
    data.update(solver=binary, mode=mode, args=args, log=log.strip(), time=clock, steps=steps,
                halved=halved, dt=dt, held=held, cells=digest(state), driver=digest(raw[-32:]),
                checkpoint=digest(raw), history=Path("run/history.tsv").read_text())
    print(json.dumps(data, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    probe(*sys.argv[1:])
