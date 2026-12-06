"""Compare complete Slurm wave periods in the laboratory and mesh rest frames."""

import argparse
import math
import os
from pathlib import Path

from evolution_inputs import RIGID_REST_FRAME, RIGID_REST_OPTION, boost_velocity, require
from oblique_wave import END
from review_boost import compare_snapshot
from review_evolution import read
from review_slurm_wave_period import replay, write


def compare(plan):
    observed = {}
    endpoints = {}
    for frame in ("laboratory", RIGID_REST_FRAME):
        selection = plan["cases"][frame]
        snapshots = {0.: {}, END: {}}

        def capture(_step, time, owner, winding, state):
            require(time in snapshots and owner not in snapshots[time],
                    "one state per original owner and endpoint")
            snapshots[time][owner] = winding, state

        case, native, physical = replay(Path(selection["directory"]), selection, observe_cell=capture)
        require(native["invocation"] == case["args"], "actual native frame selection")
        observed[frame] = dict(case=case, native=native, physical=physical)
        endpoints[frame] = snapshots

    laboratory, rest = (observed[frame] for frame in ("laboratory", RIGID_REST_FRAME))
    base, shifted = laboratory["case"], rest["case"]
    require(base["motion"] == "rigid" and "frame" not in base and "boost" not in base
            and shifted.get("frame") == RIGID_REST_FRAME
            and shifted["args"] == [RIGID_REST_OPTION, *base["args"]],
            "matched laboratory and mesh rest frame pair")
    restored_case = dict(shifted, args=shifted["args"][1:])
    del restored_case["frame"]
    require(base == restored_case and laboratory["native"]["slurm_job"] != rest["native"]["slurm_job"],
            "same original motion catalog, profile, build and resource request in distinct runs")
    require(laboratory["physical"]["final"]["step"] == rest["physical"]["final"]["step"],
            "same accepted-step count in both frames")

    boost = boost_velocity(shifted)
    parallel = {"travelling": 0, "standing": 1}[base["wave"]]
    points = [compare_snapshot(endpoints["laboratory"][t], endpoints[RIGID_REST_FRAME][t], t, boost, parallel)
              for t in (0., END)]
    seconds = {frame: run["native"]["seconds"] for frame, run in observed.items()}
    require(all(math.isfinite(value) and value > 0. for value in seconds.values()), "native wall times")
    speedup = seconds["laboratory"] / seconds[RIGID_REST_FRAME]
    checks = dict(physical=all(run["physical"]["passed"] for run in observed.values()),
                  transformed_geometry=all(point["geometry_passed"] for point in points),
                  transformed_state=all(point["state_passed"] for point in points),
                  native_speedup=speedup >= 2.)
    return dict(schema="m2c-slurm-rigid-rest-frame-pair-v1", boost=boost, comparison_job=os.environ["SLURM_JOB_ID"],
                cases=observed, endpoints=points, native_seconds=seconds, native_speedup=speedup,
                checks=checks, passed=all(checks.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    verdict = compare(read(args.plan))
    write(args.output, verdict)
    require(verdict["passed"], "physical or native speed gate for the rigid mesh rest frame")


if __name__ == "__main__":
    main()
