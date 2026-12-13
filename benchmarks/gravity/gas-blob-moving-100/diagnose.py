#!/usr/bin/env python3
"""Measure core mass transport and the nominal flux blend from saved snapshots."""
import argparse
import json
import math
from pathlib import Path

from check import PARAMETERS, parse, require

DIMS = [len(PARAMETERS["planes_" + axis]) for axis in "xyz"]


def peers(i):
    strides = [1, DIMS[0], DIMS[0] * DIMS[1]]
    for size, stride in zip(DIMS, strides):
        slot = i // stride % size
        for sign in (-1, 1):
            yield i + ((slot + sign) % size - slot) * stride


def diagnose(path, expected_case):
    name, _, frames, steps = parse(path)
    require(name == expected_case, f"Expected case {expected_case}")
    cohort = {i for i, c in enumerate(frames[0][2]) if math.hypot(*c[:3]) < PARAMETERS["core_radius"]}
    observations = []
    for time, n, rows in frames:
        p = [row[9] for row in rows]
        ratios = [min(min(p[i], p[j]) / max(p[i], p[j]) for j in peers(i))
                  for i in range(len(rows))]
        # This is the requested HLL fraction before any Riemann fallback.
        # It is calculated on saved states, not measured at within-step traces.
        hll = [1 - min(ratios[i], ratios[j]) ** 3
               for i in cohort for j in peers(i) if j not in cohort]
        observations.append(dict(time=time, step=n, core_mass=math.fsum(rows[i][7] for i in cohort),
                                 maximum_density=max(c[8] for c in rows),
                                 core_boundary_faces=len(hll),
                                 core_boundary_nominal_hll_weight=[min(hll), max(hll)],
                                 core_boundary_nominal_hll_weight_over_09=sum(x > 0.9 for x in hll)))
    return dict(min_dt=min(s[1] for s in steps), max_dt=max(s[1] for s in steps),
                core_ids=sorted(cohort), frames=observations)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gravity", type=Path)
    parser.add_argument("control", type=Path)
    args = parser.parse_args()
    print(json.dumps({name: diagnose(getattr(args, name), name)
                      for name in ("gravity", "control")}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
