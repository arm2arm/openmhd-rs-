"""Replay the band-limited PM solves, including the point self energy."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from band_records import check_sums, read_bands
from reference import acceleration, continuum, grid, half_modes, near
from replay import read, rms
from verify_owners import require


def potential(k, rows, mass, cells):
    # One representative per pair. Unit length and G=1. The factor of
    # two for +/- modes cancels 1/2 in the quadratic form.
    kernel = -1/(np.pi*(k*k).sum(axis=1))
    density = mass@rows.conj()
    energy = float(kernel@np.abs(density)**2)
    derivative = 2*(rows@(kernel*density)).real
    self_coeff = np.abs(rows[cells:])**2@kernel
    diagonal = float(mass[cells:]**2@self_coeff)
    derivative[cells:] -= 2*mass[cells:]*self_coeff
    return energy, diagonal, derivative


def measure(frame, records, side):
    sites, volumes, particles, mass, laws = frame
    count = len(sites)
    modes = half_modes(side)
    exact, quad_error = continuum(sites, volumes, particles, modes)
    coefficients = {}
    for law, (weights, original) in laws.items():
        field, coefficients[law] = grid(weights, mass, side, modes)
        near(field, original, "unfiltered force")
    result = {}
    for limit in sorted({1, side//2-1}):
        use = np.max(np.abs(modes), axis=1) <= limit
        k = modes[use]
        ref = acceleration(k, exact[:, use], mass, count)[2]
        band = {}
        for law, coeff in coefficients.items():
            for window in ("Raw", "Compensated"):
                values = records[law, limit, window]
                check_sums(values, mass)
                deposited, diagonal, data = values
                force = np.array(data)[:, :3]
                phi = np.array(data)[:, 3]
                # Apply one inverse CIC hat to each row. This treats
                # deposit and gather symmetrically in the direct sum.
                rows = coeff[:, use]
                if window == "Compensated":
                    rows = rows/np.prod(np.sinc(k/side)**2, axis=1)
                accel = acceleration(k, rows, mass, count)[2]
                u, d, p = potential(k, rows, mass, count)
                diff = force-ref
                band[law+"-"+window] = dict(
                    gas=rms(diff[:count]), dm=rms(diff[count:]),
                    acceleration=near(force, accel, "band acceleration"),
                    potential=near(phi, p, "band mass derivative"),
                    deposited=near(deposited, u, "deposited energy"),
                    diagonal=near(diagonal, d, "particle self energy"),
                    momentum=near(mass@force, 0., "band momentum"))
        result[str(limit)] = band
    return dict(cells=count, quadrature=quad_error, bands=result)


def evaluate(ordinary, bands, side, stop, index):
    counts = [int(line.split()[3]) for line in ordinary.splitlines()
              if line.startswith(b"FRAME ")]
    frame = read(ordinary, side, stop, index)
    return measure(frame, read_bands(bands, side, counts)[index], side)


def compare(root, side, stop, index):
    jobs, prior = [], None
    for workers in (1, 4):
        folder = root/f"{side}-{stop}-{workers}"
        job, *args = (folder/"job").read_text().split()
        require(job.isdigit() and args == [str(side), stop, str(workers)], "wrong case")
        jobs.append(int(job))
        sums = {}
        for name in ("ordinary", "bands", "result"):
            sums[name] = sha256((folder/name).read_bytes()).hexdigest()
        require(not (folder/"err").read_bytes(), "stderr")
        require(prior is None or prior == sums, "thread mismatch")
        prior = sums
    require(len(set(jobs)) == 2, "duplicate job")
    report = evaluate((folder/"ordinary").read_bytes(), (folder/"bands").read_bytes(),
                      side, stop, index)
    return dict(side=side, stop=stop, index=index, jobs=jobs, hashes=sums, **report)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("side", type=int, choices=(4, 8, 16))
    cli.add_argument("stop", choices=("one", "end"))
    cli.add_argument("index", type=int)
    args = cli.parse_args()
    print(json.dumps(compare(**vars(args)), sort_keys=True, allow_nan=False))
