"""One real C2 energy origin or one paired AREPO gas inventory on REANA."""
from hashlib import sha256
import json
from math import fsum, pi
from pathlib import Path
import struct
import sys

import h5py
import numpy as np

from cosmic_groups import require
from fields import BOLTZMANN, GM, NEUTRAL, Inventory, heat, phase, thermal
from lineage import INITIAL, WIDTH, epoch, native
from measure import ORIGINS, read_reference

TARGETS = (1/21, 1/11)


def digest(raw):
    return sha256(raw).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def gas_totals(raw, side, first):
    n = side**3
    a, dark = native(raw, n, first)
    gas = np.frombuffer(raw, "<f8", 16*n, 48).reshape(n, 16)
    u, kg, entropy = heat(gas)
    d = fsum(gas[:, 10])
    mass, volume = fsum(gas[:, 3]), fsum(gas[:, 15])
    pd = dark[:, 4:7]*dark[:, :1]
    pg = gas[:, 4:7]
    norm = fsum(np.linalg.norm(pg, axis=1))+fsum(np.linalg.norm(pd, axis=1))
    vector = [fsum(pg[:, i])+fsum(pd[:, i]) for i in range(3)]
    kd = .5*dark[:, 0]*(dark[:, 4:7]**2).sum(axis=1)
    k = fsum(kg)+fsum(kd)
    h = fsum(u)
    released = struct.unpack_from("<d", raw, 24)[0]
    require(np.isfinite(released) and k > 0 and norm > 0, "kinematic data")
    sums = dict(heat=h, work=d, kinetic=k, kinetic_gas=fsum(kg), kinetic_dark=fsum(kd),
                released=released, gas_mass=mass, volume_error=volume/WIDTH**3-1,
                momentum=max(map(abs, vector))/norm, pressure_min=float((GM*u/gas[:, 15]).min()),
                ledger=fsum((h, d, k, released)), entropy=entropy)
    return a, dark, gas, u, sums


def opening(side):
    raw = Path("state.bin").read_bytes()
    require(digest(raw) == ORIGINS[side], "initial file")
    a, _, gas, u, sums = gas_totals(raw, side, True)
    require(a == INITIAL and not np.any(gas[:, 8:11]) and sums["released"] == 0., "opening")
    mass, volume = gas[:, 3], gas[:, 15]
    _, _, proxy = thermal(mass, volume, u, a)
    rho_b = 3*.0482*100**2/(8*pi*43.0187083681447)
    model = (mass/volume/rho_b)**GM*(1.5*BOLTZMANN/NEUTRAL)*(2.73/138)*mass
    return dict(a=a, side=side, origin=digest(raw), sums=sums, thermal=proxy,
                max_adiabatic_relative=float(abs(u/model-1).max()))


def reference(side, k):
    report = read("frame.json")
    a, dark, _ = read_reference("state.hdf5", side)
    epoch(a, TARGETS[k])
    dark[:, 4:7] *= a**1.5
    require(report["index"] == k and report["side"] == side and a == report["a"]
            and digest(dark[:, 1:].astype("<f8").tobytes()) == report["uncompressed"],
            "reference binding")
    with h5py.File("state.hdf5") as source:
        gas = source["PartType0"]
        m, u, rho = [gas[name][:] for name in ("Masses", "InternalEnergy", "Density")]
    require(all(x.shape == (side**3,) and np.isfinite(x).all() and (x > 0).all()
                for x in (m, u, rho)), "reference inventory")
    u = m*u*a**2
    v = m/rho
    delta, temp, proxy = thermal(m, v, u, a)
    inventory = Inventory(m, v, u, np.zeros_like(u))
    parts = inventory.partition(phase(delta, temp), 12)
    return dict(side=side, index=k, a=a, thermal=proxy, sums=inventory.total, phase=parts,
                partition_residual=inventory.max_residual)


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    result = {"initial": opening, "reference": reference}[command](*map(int, args))
    print(json.dumps(result, indent=2, allow_nan=False))
