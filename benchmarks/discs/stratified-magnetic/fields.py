#!/usr/bin/env python3
"""Independent endpoint check on regenerated CASEn.bin files. Requires NumPy."""
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
import struct
import sys

import numpy as np

from check import CASES, ROOT, read, require


class State(BytesIO):
    def __init__(self, raw, expected):
        head, version, size = struct.unpack_from("<16sQQ", raw)
        require(head == b"OPENMHD-RESTART\0" and version == expected, "wrong file format")
        require(size == len(raw) - 64 and hashlib.sha256(raw[:-32]).digest() == raw[-32:], "bad seal")
        super().__init__(raw[32:-32])

    def integer(self):
        return struct.unpack("<Q", self.read(8))[0]

    def block(self):
        return self.read(self.integer())

    def numbers(self, n):
        return np.frombuffer(self.read(8*n), dtype="<f8", count=n)


def vacuum_energy(masses, time, g, nu):
    """Sum every pair of planes directly in Fourier space, without the two sweeps."""
    nz, ny, nx = masses.shape
    z = ((np.arange(nz) + 0.5) / nz - 0.5) * 6
    energy = 0.5 * nu**2 * (masses.sum(axis=(1, 2)) @ z**2)
    if g == 0:
        return energy
    distance = np.abs(z[:, None] - z[None, :])
    sigma = np.fft.fft2(masses, axes=(1, 2)) / 4
    for j, b in enumerate(np.fft.fftfreq(ny, d=1/ny)):
        if j * 2 == ny:
            continue
        for i, a in enumerate(np.fft.fftfreq(nx, d=1/nx)):
            radial = (a + 1.5*time*b + nx/2) % nx - nx/2
            k = math.pi * math.hypot(radial, b)
            kernel = -np.exp(-k * distance) / k if k else distance
            f = sigma[:, j, i]
            energy += 4 * math.pi * g * np.vdot(f, kernel @ f).real
    return energy


def check(file, root, case, n, profiles=None):
    path = root / "cases" / f"{case}{n}.txt"
    row = read(path, case, n)[-1]
    outer = State(file.read_bytes(), 0x5354524154440001)
    require(outer.block().decode() == case and outer.integer() == n, "wrong case")
    require(outer.integer() == 4*row["time"], "wrong endpoint")
    payload = outer.block()
    require(not outer.read(), "trailing input")
    require(hashlib.sha256(payload).hexdigest() == path.read_text().splitlines()[-2].split()[-1],
            "endpoint hash differs from archived solver state")
    s = State(payload, 0x5348454152000004)
    s.block()
    s.block()
    nx, ny, nz = s.integer(), s.integer(), s.integer()
    lx, ly, lz, omega, q, gamma, boost, *mean = s.numbers(10)
    require(nz == n and nx == ny and (lx, ly, lz, omega, q, boost) == (2, 2, 6, 1, 1.5, 0),
            "wrong mesh or orbit")
    require(s.integer() == 3, "missing vacuum layer")
    g, nu, wall, beta = s.numbers(4)
    require(s.integer() == 1 and beta == (10 if case in ("cooled", "cooled-half") else 0), "wrong cooling or limiter")
    initial_w, t = s.numbers(2)
    initial, seam, orbit, gravity = s.numbers(20).reshape(4, 5)
    background, shear, heat = s.numbers(3)
    cells = s.numbers(9*s.integer()).reshape(nz, ny, nx, 9)
    require(not s.read() and t == row["time"], "bad state size or time")
    mass = cells[..., 0]
    rho = mass * (nx*ny*nz / (lx*ly*lz))
    potential = cells[..., 5:8]
    shift = q * omega * t
    upper = math.ceil(shift)
    weight = upper - shift

    def along_x(step):
        return (np.roll(potential, (-1, -step), axis=(2, 1)) -
                np.roll(potential, (1, step), axis=(2, 1))) * (nx / (2*lx))

    dx = (1-weight)*along_x(upper) + weight*along_x(upper-1)
    dy = (np.roll(potential, -1, 1) - np.roll(potential, 1, 1)) * (ny / (2*ly))
    padded = np.pad(potential, [(1, 1), (0, 0), (0, 0), (0, 0)], mode="edge")
    padded[[0, -1], ..., 2] *= -1
    dz = (padded[2:] - padded[:-2]) * (nz / (2*lz))
    field = np.stack([dy[..., 2] - dz[..., 1], dz[..., 0] - dx[..., 2],
                      dx[..., 1] - dy[..., 0]], axis=-1) + mean
    velocity = cells[..., 1:4] / mass[..., None]
    pressure = (gamma-1)*(cells[..., 4] * (nx*ny*nz / (lx*ly*lz))
                         - 0.5*(rho*(velocity**2).sum(axis=-1) + (field**2).sum(axis=-1)))
    z = ((np.arange(nz) + 0.5) / nz - 0.5) * lz
    w = vacuum_energy(mass, t, g, nu)
    expected = initial + seam + orbit + gravity
    expected[3] += wall
    expected[4] -= heat
    budget = np.array([math.fsum(v.flat) for v in np.moveaxis(cells[..., :5], -1, 0)]) - expected
    checks = dict(pressure=pressure.mean(), p_min=pressure.min(), rho_min=rho.min(),
                  height=math.sqrt((mass.sum(axis=(1, 2)) @ z**2)/mass.sum()),
                  vz=math.sqrt((rho * velocity[..., 2]**2).sum() / rho.sum()),
                  transverse=0.5*(field[..., :2]**2).sum(axis=-1).mean(),
                  potential=w, wall=wall, heat=heat, gravity_balance=w-initial_w+gravity[4]-background-shear)
    checks.update(zip(("mass", "px", "py", "pz", "total"), budget))
    for k, v in checks.items():
        np.testing.assert_allclose(v, row[k], atol=2e-11, rtol=2e-12, err_msg=k)
    if profiles is not None and n == 96 and case in ("slab", "toroidal"):
        profiles[case] = {
            "state_sha256": hashlib.sha256(payload).hexdigest(),
            "columns": ["z", "density", "pressure", "By"],
            "planes": [[float(f"{value:.12g}") for value in line] for line in zip(
                z, rho.mean(axis=(1, 2)), pressure.mean(axis=(1, 2)),
                field[..., 1].mean(axis=(1, 2)))],
        }
    return max(abs(v-row[k]) for k, v in checks.items())


def compare_builds(directories):
    """Compare every byte after the two build fingerprints inside each sealed state."""
    roots = (ROOT, ROOT / "integrated", ROOT / "induction", ROOT / "reference")
    require(len(directories) == len(roots), "expected four directories of checkpoints")
    result = {}
    for case, n in CASES:
        key = f"{case}{n}"
        bodies, inputs = [], []
        for source, folder in zip(roots, directories):
            raw = (Path(folder) / (key + ".bin")).read_bytes()
            receipt = json.loads((source / "manifest.json").read_text())["records"][f"cases/{key}.txt"]
            digest = hashlib.sha256(raw).hexdigest()
            require(digest == receipt["checkpoint_sha256"], "unexpected checkpoint")
            inputs.append(digest)
            outer = State(raw, 0x5354524154440001)
            require(outer.block().decode() == case and outer.integer() == n, "wrong case")
            tick = outer.integer()
            record = (source / "cases" / (key + ".txt")).read_text().splitlines()[-2].split()
            payload = outer.block()
            require(not outer.read() and tick == int(record[1])
                    and hashlib.sha256(payload).hexdigest() == record[-1], "wrong endpoint")
            state = State(payload, 0x5348454152000004)
            require(len(state.block()) == 32 and len(state.block()) == 32, "invalid build identity")
            bodies.append(state.read())
        require(bodies[0] and all(x == bodies[0] for x in bodies[1:]), f"state changed in {key}")
        result[key] = {"checkpoints": inputs, "physical_state_sha256": hashlib.sha256(bodies[0]).hexdigest()}
    return result


if __name__ == "__main__":
    if sys.argv[1:2] == ["--compare"]:
        print(json.dumps(compare_builds(sys.argv[2:]), indent=2, sort_keys=True))
        sys.exit(0)
    profiles = {}
    for case, n in CASES:
        name = f"{case}{n}"
        delta = check(Path(sys.argv[1]) / (name + ".bin"), ROOT, case, n, profiles)
        print(f"{name} maximum absolute difference {delta:.4g}")
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps(profiles, indent=2, allow_nan=False) + "\n")
