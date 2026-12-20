"""Check both particle transfers at the actual multilevel closing positions."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

from reference import TAU, acceleration, continuum, half_modes, near, particle_cic
from replay import read, rms
from replay_band import potential
from verify_density import history
from verify_live import fit_records
from verify_owners import require
from live_checkpoint import inspect_state


def shifted_coefficients(points, n, k):
    """Explicit second lattice in physical coordinates, with eight weights."""
    d = .5/n
    nodes = np.indices((n,)*3)[::-1].reshape(3, -1).T/n+d
    return particle_cic(points-d, n) @ np.exp(1j*TAU*(nodes@k.T))


def decode(lines, blocks, limit, paired):
    stream = iter(row.split() for row in lines if row.startswith(("POT ", "PHI ")))
    for i, block in enumerate(blocks):
        frame = {}
        for law in ("volume", "transport"):
            tag, number, name, k, shift, u, diag = next(stream)
            require((tag, number, name, k, shift) ==
                    ("POT", str(i), law, str(limit), str(paired).lower()), "potential identity")
            phi = []
            for j in range(block["cells"]+64):
                tag, target, value = next(stream)
                require(tag == "PHI" and int(target) == j, "field index")
                phi.append(float(value))
            frame[law] = (float(u), float(diag), np.array(phi))
        yield frame
    require(next(stream, None) is None, "trailing field sample")


def evaluate(data, native, law, clock, stop, index, executable):
    lines = data.decode("ascii").splitlines()
    require(law in ("single1", "single3", "pair1", "pair3") and clock in ("mixed", "fine")
            and stop in ("one", "end"), "unknown case")
    limit, paired = int(law[-1]), law.startswith("pair")
    blocks = history([s for s in lines if s.startswith("DENSITY ")], pilot=stop == "one")["blocks"]
    fit_records([s for s in lines if s.startswith("FIT ")], 8, blocks)
    state = inspect_state(native, 8, True, clock == "fine", blocks, executable, band=(limit, paired))
    records = list(decode(lines, blocks, limit, paired))[index]
    other = b"".join(x for x in data.splitlines(keepends=True)
                     if not x.startswith((b"POT ", b"PHI ")))
    sites, volumes, points, mass, laws = read(other, 8, stop, index)
    cells = len(sites)
    k = half_modes(2*limit+1)
    exact, quad = continuum(sites, volumes, points, k)
    target = acceleration(k, exact, mass, cells)[2]
    true_u, true_diag, _ = potential(k, exact, mass, cells)
    nodes = np.indices((8,)*3)[::-1].reshape(3, -1).T/8
    phase = np.exp(1j*TAU*(nodes@k.T))
    shift = shifted_coefficients(points, 8, k)
    result = {}
    for name, (weights, force) in laws.items():
        deposited, diagonal, phi = records[name]
        rows = weights@phase
        if paired:
            rows[cells:] = (rows[cells:]+shift)*.5
        rows /= np.prod(np.sinc(k/8)**2, axis=1)
        a = acceleration(k, rows, mass, cells)[2]
        u, d, p = potential(k, rows, mass, cells)
        errors = (near(deposited, u, "deposited"), near(diagonal, d, "particle diagonal"),
                  near(phi, p, "mass derivatives"), near(force, a, "acceleration"),
                  near(mass@force, 0., "momentum"), near(mass@phi, 2*(u-d), "energy"))
        if name == "transport":
            near(deposited-diagonal, blocks[index]["potential"][2], "live binding energy")
        diff = force-target
        result[name] = dict(gas=rms(diff[:cells]), dm=rms(diff[cells:]),
                            binding=abs((u-d)-(true_u-true_diag)), checks=errors)
    return dict(law=law, clock=clock, stop=stop, index=index, state=state,
                trace=sha256(data).hexdigest(), restart=sha256(native).hexdigest(),
                quadrature=quad, results=result)


if __name__ == "__main__":
    path, law, clock, stop, index, driver = sys.argv[1:]
    folder = Path(path)
    report = evaluate((folder/"trace").read_bytes(), (folder/"result").read_bytes(),
                      law, clock, stop, int(index), driver)
    print(json.dumps(report, allow_nan=False, sort_keys=True))
