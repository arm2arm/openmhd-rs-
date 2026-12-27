#!/usr/bin/env python3
"""Compare archived initial Alfvén induction rates without advancing a clock."""

import argparse
import hashlib
import json
from pathlib import Path

from check import records, require


CASES = {
    "alfven_initial_rate_16": (16, 4),
    "alfven_initial_rate_32": (32, 4),
    "alfven_initial_rate_32_wide": (32, 8),
}


def review(directory):
    receipt = directory / "provenance.json"
    runs = json.loads(receipt.read_text())["runs"] if receipt.exists() else None
    results = {}
    for case, grid in CASES.items():
        path = directory / f"{case}.txt"
        if runs is not None:
            require(hashlib.sha256(path.read_bytes()).hexdigest() == runs[case]["archived_sha256"],
                    f"{case}: changed archived log")
        (_, values), = records(path, case, ("RATE ",))
        n, side, raw, target, corrected, er, et, ec, residual = values
        require((n, side) == grid and min(target, corrected) > -1 and 0 <= residual <= 1e-9,
                f"{case}: grid, sign or solve residual")
        require(all(0 <= abs(bias) <= rms + 1e-13
                    for bias, rms in ((raw, er), (target, et), (corrected, ec))),
                f"{case}: inconsistent signed bias or RMS")
        gap = corrected - target
        results[case] = dict(raw=raw, target=target, corrected=corrected, raw_rms=er,
                             target_rms=et, corrected_rms=ec, solve_residual=residual,
                             gap=gap, remaining_fraction=gap / (raw - target) if raw != target else None,
                             screen_scale=(n * side ** 2) ** (-2 / 3))

    def difference(a, b):
        return {key: results[a][key] - results[b][key] for key in ("raw", "target", "corrected", "gap")}

    wide = "alfven_initial_rate_32_wide"
    return dict(cases=results, wide_minus_narrow=difference(wide, "alfven_initial_rate_32"),
                fixed_width_32_minus_16=difference(wide, "alfven_initial_rate_16"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(json.dumps(review(parser.parse_args().directory), indent=2, allow_nan=False))
