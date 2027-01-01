"""Audit the two native start files after a differing whole-file digest."""
import json
from pathlib import Path
import sys

import numpy as np

from trace import digest


def audit(old, trial):
    result = {}
    raw = [np.fromfile(p, "<f8") for p in (old, trial)]
    count = 32**3
    assert all(len(a) == 6 + 23*count and (a[4:6] == count).all() for a in raw)
    for name, lo, hi, width in [("header", 0, 6, 6), ("gas", 6, 6+16*count, 16),
                                 ("dark", 6+16*count, None, 7)]:
        a, b = [v[lo:hi].reshape(-1, width) for v in raw]
        delta = np.abs(a-b)
        result[name] = dict(changed_bits=(a.view("<u8") != b.view("<u8")).sum(0).tolist(),
                            changed_values=(a != b).sum(0).tolist(),
                            max_abs=delta.max(0).tolist(),
                            max_relative=(delta/np.maximum(np.maximum(np.abs(a), np.abs(b)),
                                                          np.finfo(float).tiny)).max(0).tolist())
    result["sha256"] = [digest(p) for p in (old, trial)]
    return result


if __name__ == "__main__":
    old, trial, output = map(Path, sys.argv[1:])
    report = audit(old, trial)
    output.write_text(json.dumps(report, indent=1, allow_nan=False) + "\n")
    print(report)
