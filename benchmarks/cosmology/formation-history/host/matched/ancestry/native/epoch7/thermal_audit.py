"""Diagnose the two AREPO inventory failures from the original HDF5 fields."""
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import sys

import h5py
import numpy as np

from compare import arepo
from cosmic_groups import require


def inspect(side):
    primary = json.loads(Path("primary.json").read_bytes())
    path = Path("donor/state.hdf5")
    require(primary["side"] == side and primary["code"] == "ref" and
            sha256(path.read_bytes()).hexdigest() == primary["state"], "state")
    data = arepo(path)
    gas = data["gas"]
    mass = gas["mass"]
    with h5py.File(path) as f:
        u = f["PartType0/InternalEnergy"][:]
    heat = (gas["energy"]-.5*(gas["momentum"]**2).sum(axis=1)/mass)/data["a"]**2
    require(len(u) == len(mass) == side**3 and np.isfinite(u).all() and
            np.isfinite(heat).all() and np.isfinite(mass).all(), "nonfinite")
    return dict(state=primary["state"], side=side, minimum_mass=float(mass.min()),
                relative_mass=fsum(mass)/primary["inventory"]["gas"]-1,
                direct_min=float(u.min()), direct_zero=int((u == 0).sum()),
                direct_negative=int((u < 0).sum()), reconstructed_zero=int((heat == 0).sum()),
                reconstructed_negative=int((heat < 0).sum()),
                positive_direct_nonpositive_recovered=int(((u > 0) & (heat <= 0)).sum()),
                max_abs_specific_error=float(abs(heat/mass-u).max()),
                signed_energy_error=fsum(heat)/fsum(mass*u)-1)


if __name__ == "__main__":
    result = inspect(int(sys.argv[2]))
    raw = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(raw)
    print("Verified", sha256(raw).hexdigest())
