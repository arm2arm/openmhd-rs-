"""One REANA trajectory, including a separate restart from its middle snapshot."""

import csv
import gzip
import hashlib
import json
import math
import os
import subprocess
import time
from pathlib import Path

PROFILES = {
    "reference": (None, 0.000125, False),
    "buckets": (None, 0.002, True),
    "opened": (0.0, 0.002, True),
    "quad": (0.3, 0.002, True),
    "half": (0.3, 0.001, True),
    "tight": (0.15, 0.002, True),
}
ORIGINAL = frozenset(PROFILES)
EXTRA = {
    "finer": (None, 0.0000625, False),
    "bucket-half": (None, 0.001, True),
    "bucket-scaled": (None, 0.001, True),
    "bucket-quarter": (None, 0.0005, True),
    "quad-scaled": (0.3, 0.001, True),
    "quad-quarter": (0.3, 0.0005, True),
    "tight-scaled": (0.15, 0.001, True),
    "tight-quarter": (0.15, 0.0005, True),
}
PROFILES.update(EXTRA)
INITIAL = 0.5
MIDDLE = 0.5019
LAST = 0.5038


def digest(body):
    return hashlib.sha256(body).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def initial():
    # 512 clustered particles and 64 low-density tracers of the same mass.
    seed = 0x5E7723E08676A111

    def draw():
        nonlocal seed
        seed = (seed * 6364136223846793005 + 1) % (1 << 64)
        return (seed >> 11) * 2.0**-53

    mass = 3 * 0.3 / (8 * math.pi) / 576
    lines = ["id,mass,x,y,z,vx,vy,vz"]
    for i in range(576):
        p = [draw() for _ in range(3)]
        if i < 512:
            p = [
                (0.085 * (1 if i & (1 << k) else -1) + 0.07 * (x - 0.5)) % 1
                for k, x in enumerate(p)
            ]
        lines.append(",".join(map(str, [i + 1, mass, *p, 0.0, 0.0, 0.0])))
    return ("\n".join(lines) + "\n").encode()


def command(profile):
    theta, cap, block = PROFILES[profile]
    force = (
        ["--gaussian-split-tsc", "0.0015"]
        if theta is None
        else ["--treepm-quadrupole", "0.0015", str(theta)]
    )
    eta = 0.005
    if profile.endswith(("-scaled", "-quarter")):
        eta *= (cap / 0.002) ** 2
    clock = ["--block-step", str(eta), "8"] if block else []
    return ["./box", "--threads", "2", *force, *clock], str(cap)


def rows(path):
    return list(csv.DictReader(Path(path).read_text().splitlines()))


def main():
    conf = json.loads(Path("case.json").read_bytes())
    exe = gzip.decompress(Path("box.gz").read_bytes())
    require(digest(exe) == conf["binary"], "binary hash")
    Path("box").write_bytes(exe)
    Path("box").chmod(0o755)
    Path("initial.csv").write_bytes(initial())
    profile = conf["case"]
    prefix, cap = command(profile)
    runs = []
    for path, source, start, epochs in [
        ("run", "initial.csv", INITIAL, [MIDDLE, LAST]),
        ("restart", "run/particles-0001.csv", MIDDLE, [LAST]),
    ]:
        Path("epochs.txt").write_text("".join(f"{e}\n" for e in epochs))
        cmd = [*prefix, source, "1", "32", "0.3", "1", "1", str(start), cap, "epochs.txt", path]
        then = time.monotonic()
        subprocess.run(
            cmd,
            check=True,
            timeout=600,
            env=dict(
                os.environ, RAYON_NUM_THREADS="2", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1"
            ),
        )
        runs.append(
            {
                "command": cmd,
                "seconds": time.monotonic() - then,
                "epochs": epochs,
                "snapshots": rows(path + "/snapshots.csv"),
                "files": {f.name: digest(f.read_bytes()) for f in Path(path).iterdir()},
            }
        )
    for i in range(2):
        require(
            runs[0]["files"][f"particles-000{i + 1}.csv"]
            == runs[1]["files"][f"particles-000{i}.csv"],
            "restart mismatch",
        )
    record = {"inputs": conf, "runs": runs, "initial": digest(initial()), "bins": []}
    if PROFILES[profile][2]:
        record["bins"] = rows("run/block_timesteps.csv")
    Path("final.gz").write_bytes(
        gzip.compress(Path("run/particles-0002.csv").read_bytes(), mtime=0)
    )
    Path("record.json").write_text(json.dumps(record, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
