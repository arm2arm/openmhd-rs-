"""On REANA only. Stage flat with the two original source files and reference-N.json."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import profile as p
import reference


def main(n):
    assert n in (32, 2048, 4096)
    print(sys.version, np.__version__, flush=True)
    original = reference.expanding
    assert reference is p.reference
    stored = json.loads(Path(f"reference-{n}.json").read_bytes())

    def recording(*args, **kwargs):
        for state in original(*args, **kwargs):
            a, x, m, v, energy, dark = state
            if a in p.AFTER:
                name = f"gas-{n}-{a:.2f}.npz"
                np.savez_compressed(name, a=a, x=x, m=m, v=v, energy=energy, dark=dark)
                print("state", name, hashlib.sha256(Path(name).read_bytes()).hexdigest(), flush=True)
            yield state

    reference.expanding = recording
    rows = p.layers(n)
    rounded = p.plain(rows)
    assert rows.keys() == stored.keys()
    for epoch, row in rows.items():
        assert row.keys() == stored[epoch].keys()
        changed = {}
        for key in row:
            here, there = np.array(rounded[epoch][key]), np.array(stored[epoch][key])
            assert here.shape == there.shape
            if not np.array_equal(here, there):
                changed[key] = [here.tolist(), there.tolist()]
        print("compare", epoch, json.dumps(changed, allow_nan=False))
    print("full", json.dumps(rows, default=lambda a: a.tolist(), allow_nan=False))
    print("identical", n, rounded == stored)


if __name__ == "__main__":
    main(int(sys.argv[1]))
