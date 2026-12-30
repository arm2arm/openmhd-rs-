"""One REANA case. Supply ./solver and, for MPI, an mpiexec on PATH."""

import hashlib
import math
from pathlib import Path
import struct
import subprocess
import sys

SIDE = 16
COUNT = SIDE**3
WIDTH = 50.0
STEP = 0.02
START = 0.25 * math.exp(-STEP)
END = 0.25 * math.exp(STEP)
MASS = WIDTH**3 * 3 * 0.308 * 100**2 / (8 * math.pi * 43.0187083681447)
GAS = 0.0482 / 0.308
RANKS = {"mpi": 3, "resume": 2}
CASES = ("shared", "coarse", "active", "half", "fine", "mpi", "resume", "mismatch")
CLOCK = "gas-flow dark-blocks-v1 0.0001 8"


def fixture():
    """Six header values, sixteen per gas cell, seven per dark particle."""
    values = [START, 0.0, 0.0, 0.0, COUNT, COUNT]
    dx = WIDTH / SIDE

    def lattice(i, offset):
        index = (i % SIDE, i // SIDE % SIDE, i // SIDE**2)
        return [(j + offset) * dx for j in index]

    for i in range(COUNT):
        site = lattice(i, 0.25)
        wave = 2 * math.pi * site[0] / WIDTH
        m = MASS * GAS * (1 + 0.02 * math.cos(wave)) / COUNT
        u = 0.1 * math.sin(wave)
        heat = 100.0
        entropy = (2 / 3) * heat * (m / dx**3) ** (-2 / 3)
        values.extend([*site, m, m * u, 0, 0, m * (heat + 0.5 * u**2)])
        values.extend([0, 0, 0, m * entropy, *site, dx**3])
    for i in range(COUNT):
        point = lattice(i, 0.75)
        phase = 2 * math.pi * point[0] / WIDTH
        point[0] += 0.02 * dx * math.sin(phase)
        # One close pair along x, straddling a former lattice midpoint.
        j = i - (7 + SIDE * (8 + 8 * SIDE))
        if j in (0, 1):
            point[0] = 8.25 * dx + j - 0.5
        values.extend([MASS * (1 - GAS) / COUNT, *point, 0.1 * math.sin(phase), 0, 0])
    return struct.pack(f"<{len(values)}d", *values)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(case):
    if case not in CASES:
        raise ValueError(case)
    restart = Path("restart.bin")
    restart.write_bytes(
        Path("mid.bin").read_bytes() if case in ("resume", "mismatch") else fixture()
    )
    print("start", digest(restart.read_bytes()), flush=True)
    label, flags = CLOCK, ["--dark-blocks", "0.0001", "8"]
    if case in ("shared", "fine"):
        label, flags = "gas-flow", []
    elif case == "coarse":
        label, flags = "gas-flow dark-blocks-v1 1 0", ["--dark-blocks", "1", "0"]
    elif case == "mismatch":
        flags = []
    Path("motion.txt").write_text(label + "\n")
    prefix = []
    if case in RANKS:
        prefix = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(RANKS[case])]
    command = [*prefix, "./solver", "gas-flow", "unused", "8"]
    subdivisions = {"half": 2, "fine": 16}.get(case, 1)
    # The driver already stops at a = 0.25 (redshift 3).
    targets = [END] if subdivisions == 1 else [
        0.25 * math.exp(STEP * i / subdivisions)
        for i in range(1 - subdivisions, subdivisions + 1)
    ]
    reports = []
    for target in targets:
        p = subprocess.run(
            [*command, str(target), "0.25", ".", *flags],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        print(p.stdout, end="", flush=True)
        if case == "mismatch":
            if p.returncode == 0 or "this run began with" not in p.stdout:
                raise RuntimeError("no clock refusal")
            if restart.read_bytes() != Path("mid.bin").read_bytes():
                raise RuntimeError("refused restart changed")
            return
        p.check_returncode()
        reports.extend(s for s in p.stdout.splitlines() if s.startswith("dark-blocks "))
        if struct.unpack_from("<d", restart.read_bytes())[0] != target:
            raise RuntimeError("incomplete step")
    Path("clocks.txt").write_text("\n".join(reports) + "\n")
    outputs = ["restart.bin", "clocks.txt"]
    if case == "mpi":
        Path("mid.bin").write_bytes(Path("a-0.2500.bin").read_bytes())
        outputs.append("mid.bin")
    for name in outputs:
        print(name, digest(Path(name).read_bytes()))


if __name__ == "__main__":
    run(sys.argv[1])
