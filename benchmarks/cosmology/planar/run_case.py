"""One independent REANA job. Only the Rust executable advances the particles."""
import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import random
import struct
import subprocess
import time

L, OM, START = 50.0, 0.3, 0.02
SEED = 20261212
CASES = {
    "uniform": (64, 0.005), "linear": (64, 0.005),
    "coarse": (64, 0.02), "medium": (64, 0.01),
    "fine": (64, 0.005), "spatial": (128, 0.005),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def expansion(a):
    return math.sqrt(OM / a**3 + (1 - OM))


def growth(a):
    # Growing solution proportional to H(a) integral da/(a H)^3.
    # Integrate after a = t^2 to remove the endpoint fractional power.
    m = 2048
    dt = math.sqrt(a) / m

    def integrand(j):
        t = dt * j
        return 2 * t**4 / (OM + (1 - OM) * t**6)**1.5

    integral = dt / 3 * math.fsum(
        (1 if j in (0, m) else 4 if j % 2 else 2) * integrand(j)
        for j in range(m + 1))
    e = expansion(a)
    f = -1.5 * OM / (OM + (1 - OM) * a**3) + 1 / (a**2 * e**3 * integral)
    return e * integral, f


def spectrum(case):
    if case == "uniform":
        return []
    if case == "linear":
        return [(1, 0, 0.01, 0.0)]
    randoms = random.Random(SEED)
    modes = []
    for j in range(17):
        for i in range(-16, 17):
            n2 = i*i + j*j
            if (j == 0 and i <= 0) or n2 > 256:
                continue
            weight = (1 + n2)**(-0.325) * math.exp(-0.5 * (n2 / 144)**2)
            modes.append((i, j, randoms.gauss(0, weight), randoms.gauss(0, weight)))
    rms = math.sqrt(math.fsum((c*c + s*s) / 2 for _, _, c, s in modes))
    return [(i, j, c * 2.4/rms, s * 2.4/rms) for i, j, c, s in modes]


def initial(case, side):
    modes = spectrum(case)
    # Evaluate waves at the same physical Q for any lattice resolution.
    dk = 2 * math.pi / L
    trig = [(math.cos(math.pi * i / side), math.sin(math.pi * i / side))
            for i in range(2 * side)]
    g, f = growth(START)
    d = g / growth(1.0)[0]
    v = START * expansion(START) * f
    mass = 3 * OM * L**3 / (8 * math.pi * side**2)
    with Path("initial.csv").open("w") as stream:
        print("id,mass,x,y,z,vx,vy,vz", file=stream)
        for iy in range(side):
            for ix in range(side):
                dx, dy = 0.0, 0.0
                for i, j, c, s in modes:
                    co, si = trig[(i * (2*ix+1) + j * (2*iy+1)) % (2 * side)]
                    amp = d * (s * co - c * si) / (dk * (i*i + j*j))
                    dx += i * amp
                    dy += j * amp
                x = (ix + 0.5) * L / side + dx
                y = (iy + 0.5) * L / side + dy
                print(1 + ix + iy * side, mass, x, y, 0, v*dx, v*dy, 0,
                      sep=",", file=stream)
    return dict(modes_sha256=sha(json.dumps(modes).encode()), modes=len(modes),
                growth=d, f=f, mass=mass, seed=SEED if len(modes) > 1 else None)


def epochs():
    start = START
    for z, count in [(9, 12), (3, 12), (1, 16), (0.5, 16), (0, 16)]:
        end = 1 / (1 + z)
        for k in range(1, count):
            yield start * (end / start)**(k / count)
        yield end
        start = end


def main():
    spec = json.loads(Path("case.json").read_text())
    case = spec["case"]
    n, cap = CASES[case]
    binary = gzip.decompress(Path("box.gz").read_bytes())
    if sha(binary) != spec["binary"] or sha(Path(__file__).read_bytes()) != spec["script"]:
        raise ValueError("unexpected binary or driver")
    exe = Path("box")
    exe.write_bytes(binary)
    exe.chmod(0o755)
    init = initial(case, n)
    Path("epochs.txt").write_text("".join(f"{a:.17e}\n" for a in epochs()))
    args = ["./box", "--threads", "1", "--planar-pm", "initial.csv", str(L),
            str(n), str(OM), "1", "1", str(START), str(cap), "epochs.txt", "run"]
    t = time.monotonic()
    env = dict(os.environ, RAYON_NUM_THREADS="1", OMP_NUM_THREADS="1",
               MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    subprocess.run(args, check=True, env=env, timeout=900)
    seconds = time.monotonic() - t
    index = list(csv.DictReader(Path("run/snapshots.csv").read_text().splitlines()))
    if len(index) != 73:
        raise ValueError("missing output")
    # Keep every position and canonical momentum without quantization. Validate
    # all implicit columns before removing redundant values.
    rows = []
    with gzip.GzipFile("states.gz", "wb", compresslevel=4, mtime=0) as pack:
        for i, row in enumerate(index):
            a = float(row["scale_factor"])
            path = Path(f"run/particles-{i:04d}.csv")
            if int(row["snapshot"]) != i or abs(a*(1+float(row["redshift"]))-1) > 1e-14:
                raise ValueError("epoch index")
            count = 0
            with path.open() as stream:
                for p in csv.DictReader(stream):
                    count += 1
                    mass, x, y, z, vx, vy, vz, qx, qy, qz = (
                        float(p[key]) for key in "mass x y z vx vy vz qx qy qz".split())
                    if not (int(p["id"]) == count and mass == init["mass"]
                            and 0 <= x < L and 0 <= y < L and z == qz == vz == 0
                            and math.isfinite(qx) and math.isfinite(qy)
                            and vx == qx / a and vy == qy / a):
                        raise ValueError("invalid state")
                    pack.write(struct.pack("<4d", x, y, qx, qy))
            if count != n*n:
                raise ValueError("particle count")
            rows.append(dict(a=a, step=int(row["step"]), csv_sha256=sha(path.read_bytes())))
    receipt = dict(spec=spec, args=args, seconds=seconds, initial=init, epochs=rows,
                   configuration=Path("run/configuration.txt").read_text(),
                   initial_sha256=sha(Path("initial.csv").read_bytes()),
                   states_sha256=sha(Path("states.gz").read_bytes()))
    Path("run.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
