#!/usr/bin/env python3
"""Read MWflow01 frames, check the projections, and reduce the stellar rings.

    python3 measure.py DIRECTORY ROWS

DIRECTORY contains kinetic/ and thermal/ as written by wind-disc. Use the
unrounded driver rows for the fluxes. The only measurements added from the
single-precision pictures are the stellar Fourier amplitudes and angles.
"""
import csv
from hashlib import sha256
from pathlib import Path
import struct
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bar"))
from orbits import wave
sys.path.pop(0)

KPC_KM = 3.085677581491367e16
SECONDS_PER_YEAR = 365.25 * 86400
CASES = ("thermal", "kinetic")


def picture(path):
    raw = path.read_bytes()
    magic, cells, stars, time = struct.unpack_from("<8sQQd", raw)
    if magic != b"MWflow01" or len(raw) != 32 + 40 * cells + 20 * stars:
        raise ValueError(f"{path}: invalid frame")
    data = np.frombuffer(raw, "<f4", offset=32).astype(float)
    gas = data[:10 * cells].reshape(cells, 10)
    star = data[10 * cells:].reshape(stars, 5)
    if not (np.isfinite(data).all() and np.isfinite(time) and
            np.all(gas[:, 6:8] > 0) and np.all(gas[:, 8] >= 0) and np.all(star[:, 3] > 0)):
        raise ValueError(f"{path}: invalid state")
    return time, gas, star


def fluxes(gas):
    x, y, z, _, _, vz, mass = gas[:, :7].T
    slab = (np.hypot(x, y) < 15) & (abs(z) >= .75) & (abs(z) < 1.25)
    normal = vz * np.sign(z)
    rate = mass * normal * SECONDS_PER_YEAR / (0.5 * KPC_KM)
    return [rate[slab & (normal > 0) & (z > 0)].sum(),
            rate[slab & (normal > 0) & (z < 0)].sum(),
            -rate[slab & (normal < 0)].sum(), rate[slab & (normal > 50)].sum()]


def reduce(run, output):
    paths = sorted(run.glob("frame-*.bin"))
    if not paths or len(paths) != len(list(run.glob("row-*.tsv"))):
        raise ValueError(f"{run}: incomplete measurements")
    columns = (run / "columns.tsv").read_text().strip().split("\t")
    with output.open("w", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(columns + ["a2_all", "a2_inner", "r_kpc", "angle_rad",
                                   "large_out", "large_in", "sha256"])
        for i, path in enumerate(paths):
            row = (run / f"row-{i:04d}.tsv").read_text().strip().split("\t")
            record = dict(zip(columns, map(float, row), strict=True))
            time, gas, star = picture(path)
            if (path.stem != f"frame-{i:04d}" or record["frame"] != i or
                    record["cells"] != len(gas) or record["gyr"] != time or
                    abs(time - .005 * i) > 1e-12):
                raise ValueError(f"{path}: unmatched time or size")
            np.testing.assert_allclose(
                [gas[:, 8].sum(), star[star[:, 4] >= 0, 3].sum()],
                [record["sfr"], record["drawn_msun"]],
                rtol=2e-6, atol=1e-10, err_msg=str(path))
            target = [record[k] for k in ("up", "down", "in", "fast")]
            check = fluxes(gas)
            if not np.allclose(check, target, rtol=2e-6, atol=1e-10):
                # Rounding a centre onto the inclusive inner edge can add
                # a cell. Check that the entire difference is explained by
                # that one contribution. Keep the unmodified driver row.
                on_edge = (abs(gas[:, 2]) == .75) & (np.hypot(*gas[:, :2].T) < 15)
                if on_edge.sum() != 1:
                    raise ValueError(f"{path}: unexplained flux discrepancy")
                np.testing.assert_allclose(fluxes(gas[~on_edge]), target,
                                           rtol=2e-6, atol=1e-10, err_msg=str(path))
                print(f"{run.name} frame {i}: extra f32 centre at |z| = 0.75 kpc,"
                      f" signed rate differences {np.array(check) - target}")
            rings, inner, radius, phase = wave(star[:, :3], star[:, 3])
            # Keep both the full aperture in the wind protocol and the
            # phase-coherent central region of bar/PROTOCOL.md, amendment 2.
            # Additional sampling diagnostic. The equivalent cube width
            # is only a scale estimate for an irregular Voronoi cell.
            up, down, inward, _ = fluxes(gas[gas[:, 7] > .5**3])
            writer.writerow(row + [rings.max(), inner, radius, phase, up + down, inward,
                                   sha256(path.read_bytes()).hexdigest()])
    return len(paths)


if __name__ == "__main__":
    root, dest = map(Path, sys.argv[1:])
    dest.mkdir(parents=True, exist_ok=True)
    inputs = [root / case for case in CASES]
    if len({(d / "frame-0000.bin").read_bytes() for d in inputs}) != 1:
        raise ValueError("the two starting frames differ")
    lengths = [reduce(d, dest / f"{case}.tsv") for d, case in zip(inputs, CASES)]
    if lengths[0] != lengths[1]:
        raise ValueError("the endpoints differ")
    print(f"Matched frames checked at {lengths[0]} times.")
