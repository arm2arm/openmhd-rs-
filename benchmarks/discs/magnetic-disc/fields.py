#!/usr/bin/env python3
"""Check sealed periodic MRI endpoints and reduce vertical modes. Requires NumPy."""
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

import numpy as np

from audit import ROOT, sha
from check import PILOTS, read, require


def payload(raw, version):
    header, actual, size = struct.unpack_from("<16sQQ", raw)
    require(header == b"OPENMHD-RESTART\0" and actual == version, "wrong file format")
    require(size == len(raw) - 64 and hashlib.sha256(raw[:-32]).digest() == raw[-32:], "bad seal")
    return raw[32:-32]


def endpoint(path, run, part, case, n, seed, record):
    """The two registered endpoints have integer row shifts, so no interpolation is needed."""
    start, end = (0, 10) if part == "pilots" else (10, 60)
    key = path.stem
    history = run / part / (key + ".txt")
    row = read(history, case, n, seed, start, end)[0][-1]
    require(sha(path) == record["checkpoint_sha256"], "wrong endpoint file")
    outer = payload(path.read_bytes(), 0x4D52494449534302)
    length, = struct.unpack_from("<Q", outer)
    require(outer[8:8+length] == case.encode(), "wrong physical model")
    case_n, case_seed, tick, steps, size = struct.unpack_from("<5Q", outer, 8+length)
    state = outer[48+length:]
    require((case_n, case_seed, tick, steps, size) == (n, seed, 4*end, row["steps"], len(state)),
            "wrong mesh, phases, time or number of steps")
    require(hashlib.sha256(state).hexdigest() == history.read_text().splitlines()[-2].split()[-1],
            "wrong state at endpoint")
    data = payload(state, 0x5348454152000004)
    offset = 0
    for _ in range(2):  # source and executable fingerprints
        offset += 8 + struct.unpack_from("<Q", data, offset)[0]
    nx, ny, nz, lx, ly, lz, omega, q, gamma, boost, *mean = struct.unpack_from("<3Q10d", data, offset)
    require((nx, ny, nz, lx, ly, lz, omega, q, gamma, boost) == (2*n, 2*n, n, 2, 2, 1, 1, 1.5, 5/3, 0),
            "wrong geometry, orbit or thermodynamics")
    model, g, beta, regularize, _, time = struct.unpack_from("<QddQdd", data, offset+104)
    require((model, g, beta, regularize, time) == (2, .05, 10, 1, end), "wrong sources or time")
    # Sum the cell integrals and the signed ledger independently,
    # including the shear work and removed thermal energy at full precision.
    ledger = np.frombuffer(data, dtype="<f8", count=23, offset=offset+152)
    count, = struct.unpack_from("<Q", data, offset+152+23*8)
    raw = data[offset+152+24*8:]
    require(count == nx*ny*nz and len(raw) == count*72, "wrong cell payload size")
    digest = hashlib.sha256(raw).hexdigest()
    if "cells_sha256" in record:
        require(digest == record["cells_sha256"], "wrong cell payload")
    a = np.frombuffer(raw, dtype="<f8").reshape(nz, ny, nx, 9)
    initial, seam, orbit, gravity = ledger[:20].reshape(4, 5)
    heat = ledger[-1]
    residual = math.fsum([math.fsum(a[..., 4].flat), -initial[4], -seam[4], -orbit[4], -gravity[4], heat])
    np.testing.assert_allclose(residual, row["total"], atol=2e-11, rtol=0.)
    rho = a[..., 0]*nz**3
    v = a[..., 1:4]/a[..., 0:1]
    potential = a[..., 5:8]
    shift = int(q*omega*time)
    require(shift == q*omega*time, "fractional shear")
    dx = (np.roll(potential, (-1, -shift), axis=(2, 1)) -
          np.roll(potential, (1, shift), axis=(2, 1)))*nz/2
    dy = (np.roll(potential, -1, axis=1) - np.roll(potential, 1, axis=1))*nz/2
    dz = (np.roll(potential, -1, axis=0) - np.roll(potential, 1, axis=0))*nz/2
    delta = np.stack([dy[..., 2]-dz[..., 1], dz[..., 0]-dx[..., 2], dx[..., 1]-dy[..., 0]], axis=-1)
    field = delta + mean
    magnetic = 0.5*(field**2).sum(-1)
    pressure = (gamma-1)*(a[..., 4]*nz**3 - 0.5*rho*(v**2).sum(-1) - magnetic)
    x = (np.arange(nx)+.5)/nz-1
    spectrum = abs(np.fft.fft(delta, axis=1, norm="forward"))**2
    energy = 0.5*(delta**2).sum(-1).mean()
    measured = dict(pressure=pressure.mean(), energy=energy, maxwell=-np.mean(field[..., 0]*field[..., 1]),
                    reynolds=np.mean(rho*v[..., 0]*(v[..., 1]+q*omega*x)),
                    y_fraction=spectrum[:, 1:].sum()/spectrum.sum() if energy else 0.,
                    p_min=pressure.min(), rho_min=rho.min(), magnetic=magnetic.mean())
    for name, value in measured.items():
        np.testing.assert_allclose(value, row[name], rtol=6e-12, atol=1e-11, err_msg=name)
    # By Parseval the energy in the vertical mean is the k_z = 0 energy.
    flat = 0.5*(delta.mean(axis=0)**2).sum(-1).mean()
    return dict(cells_sha256=digest, energy=float(energy), vertical_mean_energy=float(flat),
                energy_residual=residual,
                max_difference=float(max(abs(value-row[name]) for name, value in measured.items())))


def reduce_states(version, directory):
    run = ROOT / version
    records = json.loads((run / "manifest.json").read_text())["records"]
    report = {}
    for case, n, seed in PILOTS:
        key = ("m" if case == "turbulent" else "h") + f"{n}s{seed}"
        if version == "heat" and key != "m16s29":
            continue
        for part in ("pilots", "extensions"):
            path = directory / part / (key + ".bin")
            name = part + "/" + key
            report[name] = endpoint(path, run, part, case, n, seed, records[name + ".txt"])
    return report


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("use fields.py VERSION CHECKPOINT_DIRECTORY OUTPUT_JSON")
    summary = reduce_states(sys.argv[1], Path(sys.argv[2]))
    Path(sys.argv[3]).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
