"""Measure the registered B01 joint boosts from two original C02 wave runs."""

import argparse
import json
import math
from pathlib import Path
import re
from uuid import UUID

from evolution_inputs import COMPACT_CELL_AVERAGES, RESOLVED_FACE_RESUME_MODE, boost_velocity, split_checkpoint_translation
from initial_geometry import require
from oblique_wave import AMPLITUDE, END, PRESSURE, primitive
from review_evolution import review
from review_initial import LOCAL_LIMIT, MEAN_LIMIT, number

BOOST_LIMIT = 1e-8


def undo_boost(conserved, boost):
    mass, *momentum, energy = conserved
    kinetic = .5 * mass * math.fsum(b*b for b in boost)
    work = math.fsum(p*b for p,b in zip(momentum,boost))
    return [mass, *(p-mass*b for p,b in zip(momentum,boost)), math.fsum((energy,-work,kinetic))]


def state_groups(cell, boost):
    volume = cell[6]
    mass, px, py, pz, energy = undo_boost(cell[7:12],boost)
    return (
        (mass/volume,), (px/volume,py/volume,pz/volume), (energy/volume,),
        (cell[20],), tuple(cell[16:19]),
    )


def compare_snapshot(base, shifted, time, boost, parallel):
    require(len(base) > 0 and base.keys() == shifted.keys(), "matched persistent owners")
    energy = primitive(0.,0.,parallel)["energy_density"]
    groups = (
        ("mass_density", 1., 1.), ("momentum_density", AMPLITUDE, math.sqrt(2*energy)),
        ("energy_density", energy, energy), ("pressure", PRESSURE, PRESSURE),
        ("magnetic", AMPLITUDE, math.sqrt(1+AMPLITUDE**2)),
    )
    maximum_geometry = 0.
    volumes = []
    errors = [[] for _ in groups]
    for owner, (old_winding,old) in base.items():
        new_winding,new = shifted[owner]
        require(old[6] > 0 and new[6] > 0, "positive volumes in the common frame")
        # Both exported centroid offsets are already in the owner's chart.
        maximum_geometry = max(maximum_geometry, abs(new[6]-old[6])/old[6],
            *(abs(math.fsum((b,j,-u*time,-a,-i))) for a,b,i,j,u in
              zip(old[:3],new[:3],old_winding,new_winding,boost)),
            *(abs(a-b) for a,b in zip(old[3:6],new[3:6])))
        volumes.append(old[6])
        for column,a,b in zip(errors,state_groups(old,(0.,0.,0.)),state_groups(new,boost)):
            column.append([*(old[6]*abs(x-y) for x,y in zip(a,b)), old[6]*math.dist(a,b)])
    volume = math.fsum(volumes)
    measures = {}
    maxima = 0.
    for (field,amp,scale), samples in zip(groups,errors):
        *components, vector = (math.fsum(column)/volume for column in zip(*samples))
        maxima = max(maxima, max(*components,vector)/min(amp,scale))
        measures[field] = dict(amplitude_scale=amp, state_scale=scale,
            component_L1_over_amplitude=[x/amp for x in components], vector_L1_over_amplitude=vector/amp,
            component_L1_over_state=[x/scale for x in components], vector_L1_over_state=vector/scale)
    return dict(time=time, owners=len(base), maximum_geometry=maximum_geometry,
                maximum_normalized_L1=maxima, measures=measures,
                geometry_passed=maximum_geometry <= LOCAL_LIMIT, state_passed=maxima <= BOOST_LIMIT)


def pair(base, shifted, workers):
    bodies = []
    snapshots = []
    for path in (base,shifted):
        seen = {0.:{}, END:{}}

        def capture(_step,time,owner,winding,values):
            require(time in seen and owner not in seen[time], "exact initial or final owner")
            seen[time][owner] = winding,values

        bodies.append(review(path/"inputs",path/"outputs",workers,observe_cell=capture))
        snapshots.append(seen)
    baseline, boosted = bodies
    old, new = baseline["case"],boosted["case"]
    boost = boost_velocity(new)
    require("boost" not in old and "boost" in new and old.get("face_reconstruction") == COMPACT_CELL_AVERAGES
            and baseline["workflow"] != boosted["workflow"]
            and {k:v for k,v in old.items() if k != "args"} ==
                {k:v for k,v in new.items() if k not in ("args","boost")},
            "same frozen wave, build, catalog, clock and resource selections")
    parallel = {"travelling":0,"standing":1}[old["wave"]]
    checks = [compare_snapshot(snapshots[0][time],snapshots[1][time],time,boost,parallel) for time in (0.,END)]
    return dict(schema="m2c-b01-joint-wave-boost-v1", boost=list(boost),
                baseline=baseline, boosted=boosted, snapshots=checks,
                passed=all(row["passed"] for row in bodies)
                       and all(row["geometry_passed"] and row["state_passed"] for row in checks))


def checkpoint_workflow_id(value):
    require(type(value) is str, "checkpoint workflow identity")
    if re.fullmatch(r"slurm/[1-9][0-9]*", value) is not None:
        return value
    return str(UUID(value))


def deforming_pair(baseline, boosted):
    """Compare two independently reconstructed reports for one complete wave window."""
    old, new = baseline["case"], boosted["case"]
    old_split, new_split = split_checkpoint_translation(old), split_checkpoint_translation(new)
    if old_split is None:
        require(new_split is None and "boost" not in old and "boost" in new, "same original first-window profile")
        boost = boost_velocity(new)
    else:
        require(new_split is not None and old["args"][0] == new["args"][0]
                and old["boost"] == 0 and new["boost"] in (1, 2),
                "same split B01 profile and explicit zero-boost baseline")
        boost = new_split
    window = old["window"]
    continuing = window > 1
    frame_fields = ("args", "boost", "parent_sha256") if continuing else ("args", "boost")
    require(old["wave"] in ("standing", "travelling")
            and (old["mesh"], old["motion"], old["n"], old["event_level"], old["cap_count"])
                == ("regular", "deforming", 8, 8, 128)
            and type(window) is int and (old_split is not None and old["args"][0] == RESOLVED_FACE_RESUME_MODE
                                         if continuing else window == 1)
            and {k: v for k, v in old.items() if k not in frame_fields}
                == {k: v for k, v in new.items() if k not in frame_fields}
            and checkpoint_workflow_id(baseline["workflow"]) != checkpoint_workflow_id(boosted["workflow"]),
            "same deforming wave, build, catalog, clock cap and resources")
    start, stop = 0., END / old["cap_count"]
    if continuing:
        start, stop = baseline["initial"]["time"], baseline["final"]["time"]
        parents = [case.get("parent_sha256", "") for case in (old, new)]
        require(0 < start < stop <= END and len(set(parents)) == 2
                and all(re.fullmatch(r"[0-9a-f]{64}", digest or "") for digest in parents),
                "two distinct reviewed parent checkpoints at a common noninitial window")
    snapshots = []
    for report in (baseline, boosted):
        require(report["schema"] == "m2c-oblique-metric-checkpoint-review-v1"
                and report["passed"] is True and report["initial"]["time"] == start
                and report["final"]["time"] == report["checkpoint"]["time"] == stop
                and report["intervals"] == len(report["ledgers"]) >= 256
                and (report["compulsory_face_samples"] >= 0 if continuing
                     else report["compulsory_face_samples"] > 0 and
                     any(row["ledger"]["born"] > 0 for row in report["ledgers"])),
                "complete independently reviewed deforming window")
        if continuing:
            require(report["parent_sha256"] == report["case"]["parent_sha256"]
                    and (report["clock"]["start"], report["clock"]["end"]) == (start, stop)
                    and (report["checkpoint"]["window"], report["checkpoint"]["level"]) == (window, 8)
                    and re.fullmatch(r"[0-9a-f]{64}", report["checkpoint"]["sha256"]),
                    "same reviewed parent, clock and level-eight endpoint")
        endpoints = report["boost_endpoints"]
        require(len(endpoints) == 2, "both reviewed endpoints")
        cells = []
        for rows in endpoints:
            snapshot = {}
            for row in rows:
                tag, owner, x, y, z, *fields = row.encode("ascii").split()
                require(tag == b"CELL" and owner not in snapshot and len(fields) == 35,
                        "one exact row per endpoint cell")
                snapshot[owner] = ((int(x), int(y), int(z)), [number(word) for word in fields])
            require(len(snapshot) == old["n"] ** 3, "complete endpoint owner inventory")
            cells.append(snapshot)
        snapshots.append(cells)
    parallel = int(old["wave"] == "standing")
    comparisons = [compare_snapshot(a, b, t, boost, parallel)
                   for a, b, t in zip(*snapshots, (start, stop))]
    mean = [math.dist(baseline[k]["volume_mean_B"], boosted[k]["volume_mean_B"]) / math.hypot(1., AMPLITUDE)
            for k in ("initial", "final")]
    result = dict(schema="m2c-b01-deforming-window-boost-v1", boost=list(boost), wave=old["wave"],
                catalog_sha256=old["catalog_sha256"], source=old["source"], binary=old["binary"],
                native_workflows=[report["workflow"] for report in (baseline, boosted)],
                raw_sha256=[report["raw_sha256"] for report in (baseline, boosted)],
                intervals=[report["intervals"] for report in (baseline, boosted)],
                snapshots=comparisons, scaled_mean_difference=mean,
                passed=max(mean) <= MEAN_LIMIT and all(row["geometry_passed"] and row["state_passed"]
                                                       for row in comparisons))
    if continuing:
        result.update(window=window, parent_sha256=parents,
                      checkpoint_sha256=[report["checkpoint"]["sha256"] for report in (baseline, boosted)])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline",type=Path)
    parser.add_argument("boosted",type=Path)
    parser.add_argument("result",type=Path)
    parser.add_argument("--workers",type=int)
    parser.add_argument("--deforming-window",action="store_true")
    args = parser.parse_args()
    if args.deforming_window:
        result = deforming_pair(json.loads(args.baseline.read_bytes()), json.loads(args.boosted.read_bytes()))
    else:
        if args.workers is None:
            parser.error("--workers is required for a native full-period pair")
        result = pair(args.baseline,args.boosted,args.workers)
    with args.result.open("x") as stream:
        json.dump(result,stream,sort_keys=True,indent=2,allow_nan=False)
        stream.write("\n")
