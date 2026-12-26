"""Independent, read-only reduction of the 50 Myr checkpoints (NumPy).

Reconstruct shell fluxes without reusing the REANA measurement code. At
the largest speed/escape ratio in each shell, also compute the unsoftened
point-mass potential of all other gas and particles without spherical averaging.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np


def audit(path, row):
    data = path.read_bytes()
    if (hashlib.sha256(data).hexdigest() != row["state_sha256"]
            or hashlib.sha256(data[:-32]).digest() != data[-32:]):
        raise ValueError(f"{path.name} checksum")
    words = np.frombuffer(data[:-32], dtype="<f8")
    n, nb = row["cells"], row["particles"]
    end = 42 + 13 * n
    gas = words[42:end].reshape(n, 13)
    bodies = words[end + 1:end + 1 + 11 * nb].reshape(nb, 11)
    kinds = bodies[:, 1].view("<u8")
    old = bodies[(kinds == 1) | (kinds == 2)]
    frame = np.average(old[:, 5:11], axis=0, weights=old[:, 2])
    if not np.allclose(frame, row["frame"], rtol=0, atol=1e-9):
        raise ValueError("stellar frame")
    positions = np.vstack([gas[:, 1:4], bodies[:, 5:8]])
    rel = positions - frame[:3]
    r = np.linalg.norm(rel, axis=1)
    masses = np.concatenate([gas[:, 4], bodies[:, 2]])
    v = gas[:, 6:9] / gas[:, 4, None] - frame[3:]
    vr = (v * rel[:n]).sum(axis=1) / r[:n]
    speed = np.linalg.norm(v, axis=1)
    # Interior and exterior contributions in independent cumulative sums.
    order = np.argsort(r)
    m = masses[order]
    x = r[order]
    left = np.cumsum(m) / x
    right = np.cumsum((m / x)[::-1])[::-1] - m / x
    esc = np.empty_like(r)
    esc[order] = np.sqrt(2 * words[1] * (left + right))
    ratios = speed / esc[:n]
    measurements = {}
    for radius, width in [(20, 10), (200, 40)]:
        shell = (r[:n] >= radius - width / 2) & (r[:n] < radius + width / 2)
        out = shell & (vr > 0)
        ref = row["shells"][str(radius)]
        scale = 1e10 * 31557600 / 3.085677581491367e16 / width
        rate = masses[:n] * vr * scale
        for key, actual in [("cells", shell.sum()), ("out", rate[out].sum()),
                            ("inward", -rate[shell & (vr < 0)].sum()),
                            ("unbound_out", rate[out & (ratios > 1)].sum())]:
            if not math.isclose(actual, ref[key], rel_tol=1e-9, abs_tol=1e-10):
                raise ValueError(f"{path.name} {radius} kpc {key}")
        # At time zero purely circular motion can give a radial velocity of
        # either sign at machine precision. Avoid ranking that roundoff.
        if row["myr"] == 0 or not out.any():
            continue
        i = np.argmax(np.where(out, ratios, -1.0))
        if not math.isclose(ratios[i], ref["max_speed_ratio"], rel_tol=1e-9):
            raise ValueError("fastest outward gas")
        separation = np.linalg.norm(positions - positions[i], axis=1)
        separation[i] = np.inf
        direct = np.sqrt(2 * words[1] * np.sum(masses / separation))
        measurements[radius] = dict(speed_kms=float(speed[i]), radial_kms=float(vr[i]),
                                    spherical_escape_kms=float(esc[i]),
                                    direct_escape_kms=float(direct))
    return measurements


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path, help="directory with CASE/outputs/state-NNN.bin")
    parser.add_argument("--rows", type=Path, default=Path(__file__).parent / "rows")
    args = parser.parse_args()
    checks = {}
    for case in ("wind", "control"):
        rows = (args.rows / case / "flow.jsonl").read_text().splitlines()
        checks[case] = {}
        for myr in range(0, 201, 50):
            path = args.raw / case / "outputs" / f"state-{myr:03}.bin"
            checks[case][myr] = audit(path, json.loads(rows[myr // 5]))
    print(json.dumps(checks, indent=2, allow_nan=False))
