"""Preserve the independent short clock checks for each noncentral softening."""
import math

from history import CASES, CLOCKS, EPS, require

LIMITS = dict(position_rms_over_softening=0.00207873, relative_velocity_rms=0.0005504)


def checks(key, row):
    eps, cap, _ = CASES[key]
    require(row["reference"] == key.split("-")[0]+"-s123" and row["softening"] == eps,
            "wrong late reference")
    n = 2 if cap == .0025 else 4
    require(row["steps"] == n and row["mixed"] == n, "late steps")
    bands = row["bands"]
    require([(r["low"], r["high"]) for r in bands] == [(2, 4), (4, 8), (8, 12), (12, 16)]
            and all(type(r["passed"]) is bool for r in bands), "power inventory")
    metrics = {k: row[k] for k in LIMITS}
    require(all(math.isfinite(x) and x >= 0 for x in metrics.values()), "invalid particle error")
    return dict(power=all(r["passed"] for r in bands),
                **{k: x <= LIMITS[k] for k, x in metrics.items()})


def release(early, late):
    require(set(early) == set(late) == set(CASES), "short stages incomplete")
    for key in early:
        require(early[key]["stage"] == "early" and early[key]["case"] == key
                and early[key]["clock"]["steps"] == (1 if CASES[key][1] == .0025 else 2),
                "wrong early stage")
    decisions = {k: checks(k, v) for k, v in late.items()}
    return decisions, {tag: all(all(decisions[tag+"-"+c].values()) for c in CLOCKS) for tag in EPS}
