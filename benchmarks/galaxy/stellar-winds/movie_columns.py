#!/usr/bin/env python3
"""Measure foreground dust and save the stellar phase space for one sample."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

from light import GYR, catalogue
from measure import picture
from sightlines import HERE, check_rays, column, geometry


def velocities(path):
    raw = np.fromfile(path, dtype="<f8")
    n = 42 + 13*int(raw.view("<u8")[41])
    b = raw[n+1:n+1+int(raw.view("<u8")[n])*11].reshape(-1, 11)
    kind = b[:, 1].view("<u8")
    light = b[(kind >= 1) & (kind <= 3)]
    identifiers = light[:, 0].view("<u8")
    if len(np.unique(identifiers)) != len(identifiers):
        raise ValueError(f"{path} has duplicate stellar identifiers")
    bulge = b[kind == 2]
    bulk = np.average(bulge[:, 8:11], axis=0, weights=bulge[:, 2])
    return identifiers, (light[:, 8:11] - bulk)/GYR  # kpc per Gyr


def measure(runs, states, output, case, i, archive=HERE):
    path = states/case/"snapshots"/f"{i:04d}.bin"
    frame = runs/case/f"frame-{i:04d}.bin"
    record = (archive/"rows"/f"{case}.tsv").read_text().splitlines()[i+1].split("\t")
    if int(record[0]) != i or sha256(frame.read_bytes()).hexdigest() != record[-1]:
        raise ValueError(f"{case} frame {i} does not match the published data")
    digest = sha256(path.read_bytes()).hexdigest()
    if i == 100:
        evidence = json.loads((archive/"evidence.json").read_text())["cases"][case]
        if digest != evidence["restart_sha256"]:
            raise ValueError("the final checkpoint changed")
    return columns(path, frame, output, case, i, digest)


def columns(path, frame, output, case, i, digest):
    """Render a sealed state. The paired archive is checked separately on collection."""
    t, gas, star = picture(frame)
    end, tag, x, mass, z, born = catalogue(path)
    ids, v = velocities(path)
    if abs(t-i*.005) > 1e-12 or end != t or not np.isfinite(v).all():
        raise ValueError(f"{case} sample {i} has invalid time or velocity")
    keep = tag != 2
    np.testing.assert_array_equal(mass[keep].astype("<f4"), star[:, 3])
    np.testing.assert_array_equal(born[keep].astype("<f4"), star[:, 4])
    np.testing.assert_allclose(x[keep], star[:, :3], rtol=2e-7, atol=2e-9)
    mesh, info = geometry(path, gas)
    if (i == 0) != (info["dusty_cells"] == 0):
        raise ValueError(f"{case} unexpected dust selection at {i}")
    cols = []
    errors = []
    for axis in (1, 2):
        sigma = column(x, axis, mesh)
        error = check_rays(x, axis, mesh, sigma) if info["dusty_cells"] else None
        cols.append(sigma)
        errors.append(error)
    info.update(index=i, case=case, time_gyr=t, stars=len(ids), checkpoint=digest,
                max_column_error=errors, max_column=[float(s.max()) for s in cols])
    dest = output/case
    dest.mkdir(parents=True, exist_ok=True)
    name = f"{i:04d}"
    tmp = dest/f"{name}.tmp.npz"
    np.savez(tmp, t=t, ids=ids, x=x, v=v, tag=tag, mass=mass, z=z, born=born, sigma=cols)
    (dest/f"{name}.json").write_text(json.dumps(info, allow_nan=False)+"\n")
    tmp.replace(dest/f"{name}.npz")
    return info


if __name__ == "__main__":
    runs, states, dest = map(Path, sys.argv[1:4])
    archive = Path(sys.argv[7]) if len(sys.argv) > 7 else HERE
    for number in range(int(sys.argv[5]), int(sys.argv[6])+1):
        print(measure(runs, states, dest, sys.argv[4], number, archive), flush=True)
