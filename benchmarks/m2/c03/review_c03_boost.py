"""Compare a C03 laboratory-frame joint boost with its fixed base run (frozen C03 boost gate).

Both runs are matched by cell ID at t=0 (the native initial exports) and at
t=T (the final snapshots). The boosted generator is moved back by b*t using
its winding, and its conserved integrals are transformed back with
p' = p - M b and E' = E - b.p + M|b|^2/2. Volume-weighted L1 differences
are normalized by the frozen fixed scales: the base initial mean density,
mean pressure and mean total-energy density, rho_mean*c_mean for momentum
with c_mean = sqrt(gamma p_mean / rho_mean), and the field scale for B.
Run with ``benchmarks/m2/c03``, ``benchmarks/m2/alfven``,
``benchmarks/m2/advection``, ``scripts`` and ``reana`` on ``PYTHONPATH``.
"""

import argparse
import json
import math
from pathlib import Path

from c03_run import final_cells, initial_cells, load_run
from review_boost import BOOST_LIMIT
from review_c03_projected_initial import MOTIONS, projected_model
from review_initial import LOCAL_LIMIT, require


SCHEMA = "openmhd-c03-joint-boost-v1"
FROZEN = json.loads(Path(__file__).with_name("freeze_v1.json").read_bytes())["limits"]["boost"]
# The tube_z loop gate covers its magnetic field only; every other gate is BOOST_LIMIT.
LOOP_FIELD = "c03-field-advection-v1:tube_z"
LOOP_LIMIT = FROZEN["limits"][LOOP_FIELD]
require(FROZEN["geometry"] == LOCAL_LIMIT and LOOP_LIMIT == 1e-3
        and all(v == BOOST_LIMIT for k, v in FROZEN["limits"].items() if k != LOOP_FIELD),
        "boost limits equal freeze_v1.json")
GROUPS = ("mass_density", "momentum_density", "energy_density", "pressure", "magnetic")


def undo_boost(conserved, boost):
    mass, *momentum, energy = conserved
    kinetic = .5 * mass * math.fsum(b * b for b in boost)
    work = math.fsum(p * b for p, b in zip(momentum, boost))
    return [mass, *(p - mass * b for p, b in zip(momentum, boost)), math.fsum((energy, -work, kinetic))]


def groups(cell, boost):
    volume = cell["volume"]
    mass, px, py, pz, energy = undo_boost(cell["conserved"], boost)
    return ((mass / volume,), (px / volume, py / volume, pz / volume), (energy / volume,),
            (cell["pressure"],), tuple(cell["magnetic"]))


def scales(base, gamma, field_scale):
    volume = math.fsum(cell["volume"] for cell in base.values())
    density = math.fsum(cell["conserved"][0] for cell in base.values()) / volume
    pressure = math.fsum(cell["pressure"] * cell["volume"] for cell in base.values()) / volume
    energy = math.fsum(cell["conserved"][4] for cell in base.values()) / volume
    speed = math.sqrt(gamma * pressure / density)
    values = dict(mass_density=density, momentum_density=density * speed, energy_density=energy,
                  pressure=pressure, magnetic=field_scale)
    require(all(math.isfinite(v) and v > 0 for v in values.values()), "fixed nonzero comparison scales")
    return values


def compare(base, boosted, time, boost, scale):
    require(len(base) > 0 and base.keys() == boosted.keys(), "matched persistent owners")
    geometry = 0.
    volumes, errors = [], {name: [] for name in GROUPS}
    for owner, old in base.items():
        new = boosted[owner]
        require(old["volume"] > 0 and new["volume"] > 0, "positive volumes in the common frame")
        geometry = max(geometry, abs(new["volume"] - old["volume"]) / old["volume"],
                       *(abs(math.fsum((b, j, -u * time, -a, -i))) for a, b, i, j, u in
                         zip(old["position"], new["position"], old["winding"], new["winding"], boost)))
        if old["offset"] is not None:
            geometry = max(geometry, *(abs(a - b) for a, b in zip(old["offset"], new["offset"])))
        volumes.append(old["volume"])
        for name, a, b in zip(GROUPS, groups(old, (0., 0., 0.)), groups(new, boost)):
            errors[name].append([*(old["volume"] * abs(x - y) for x, y in zip(a, b)), old["volume"] * math.dist(a, b)])
    volume = math.fsum(volumes)
    measures = {}
    for name in GROUPS:
        *components, vector = (math.fsum(column) / volume / scale[name] for column in zip(*errors[name]))
        measures[name] = dict(scale=scale[name], component_L1_over_scale=components, vector_L1_over_scale=vector,
                              maximum=max(*components, vector))
    require(math.isfinite(geometry), "finite geometry difference")
    return dict(time=time, owners=len(base), maximum_geometry=geometry,
                geometry_passed=geometry <= LOCAL_LIMIT, measures=measures)


def review(base_folder, boosted_folder):
    base_case, base_report = load_run(base_folder)
    case, report = load_run(boosted_folder)
    require(base_case["motion"] == "fixed" and case["motion"] in ("boost-b1", "boost-b2")
            and {k: v for k, v in base_case.items() if k != "motion"} == {k: v for k, v in case.items() if k != "motion"},
            "same frozen fixture, resolution, clock, build and targets for the base and its boost")
    boost = MOTIONS[case["motion"]][0]
    fixture, n = case["fixture"], case["n"]
    gamma, end, field_scale, *_ = projected_model(fixture)
    require(case["end"] == end and n == 16, "frozen boost endpoint and 16^3 resolution")
    snapshots = []
    for time, reader in ((0., initial_cells), (end, None)):
        if reader is None:
            (old, t0), (new, t1) = final_cells(base_folder, n), final_cells(boosted_folder, n)
            require(t0 == t1 == end, "both final snapshots at the frozen endpoint")
        else:
            old, new = reader(base_folder, n), reader(boosted_folder, n)
        if time == 0.:
            scale = scales(old, gamma, field_scale)
        snapshots.append(compare(old, new, time, boost, scale))
    loop = fixture == LOOP_FIELD
    gated = ("magnetic",) if loop else GROUPS
    limit = FROZEN["limits"][fixture]
    largest = max(row["measures"][name]["maximum"] for row in snapshots for name in gated)
    physical = [base_report["physical"]["passed"], report["physical"]["passed"]]
    return dict(schema=SCHEMA, fixture=fixture, n=n, boost=list(boost), base_motion="fixed", motion=case["motion"],
                base_trace_sha256=base_report["sha256"], boosted_trace_sha256=report["sha256"],
                gated_groups=list(gated), limit=limit, geometry_limit=LOCAL_LIMIT, scales=scale,
                snapshots=snapshots, maximum_gated_L1_over_scale=largest, stitched_physical_passed=physical,
                passed=all(physical) and all(row["geometry_passed"] for row in snapshots) and largest <= limit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="fixed 16^3 run directory")
    parser.add_argument("boosted", type=Path, help="boost-b1 or boost-b2 16^3 run directory")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = review(args.base, args.boosted)
    with args.output.open("x") as stream:
        json.dump(result, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
