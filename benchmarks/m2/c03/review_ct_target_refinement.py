"""Measure the independent CT target-time refinement discrepancies."""

import argparse
import gzip
import json
from pathlib import Path
from uuid import UUID

from reference import EVOLUTION, FIXTURES, pin, record, verified
from review_athena_refinement import restrict
from review_c03_fields import ct_endpoint, difference, statistics
from review_initial import BUDGET_LIMIT, require


SCHEMA = "openmhd-c03-ct-target-refinement-v1"
RESOLUTIONS = (8, 16, 32)
MEMBERS = ("native.json", "review.json", "initial.tab.gz", "endpoint.tab.gz")


def endpoint_pair(root, n, origin):
    selected = origin["levels"][str(n)]
    source = lambda name: verified(root / f"n{n}-{name}", selected["files"][name])
    native = json.loads(source("native.json"))
    review = json.loads(source("review.json"))
    case = native["case"]
    require(native["schema"] == EVOLUTION and case["fixture"] == origin["fixture"] and case["n"] == n
            and case["calibration"] is False and case["input"] == origin["input"]
            and case["build"] == origin["build"] and case["build_workflow"] == origin["build_workflow"]
            and case.get("flux", "hlld") == origin["flux"] and native["applied_input"] == origin["input"]
            and native["command"]["returncode"] == 0 and native["command"]["timed_out"] is False,
            "original completed CT invocation under the same compiled profile")
    require(review["passed"] is True and review["physical_C03"] is False and all(review["checks"].values())
            and max(review["normalized_material_drift"]) <= BUDGET_LIMIT
            and review["origin"]["selection"] == case and review["origin"]["table"] == native["snapshots"]["initial"]["table"],
            "same independently verified budget and original cycle zero")
    observed = {}
    diagnostics = {}
    for label, stamp in (("initial", 0.), ("endpoint", origin["time"])):
        event = native["snapshots"][label]
        zipped = source(label + ".tab.gz")
        data = gzip.decompress(zipped)
        require(pin(zipped) == event["compressed_table"] and pin(data) == event["table"]
                and event["time"] == stamp and ((event["cycle"] == 0) == (stamp == 0)),
                "same native array at each declared time and cycle")
        grid, facts = ct_endpoint(data, n, stamp, event["cycle"])
        require(review["diagnostics"][label] == facts, "same independently observed CT divergence and minima")
        observed[label] = grid
        diagnostics[label] = facts
    return observed, diagnostics


def analyze(root, origin):
    name, time = origin["fixture"], origin["time"]
    require(name in FIXTURES and time == float(FIXTURES[name])
            and set(origin["levels"]) == {str(n) for n in RESOLUTIONS}
            and all(set(level["files"]) == set(MEMBERS) for level in origin["levels"].values()),
            "one closed three-resolution independent CT comparison")
    identities = [origin["build_workflow"], *(level["workflow"] for level in origin["levels"].values())]
    require(len(set(identities)) == len(identities) and all(str(UUID(uid)) == uid for uid in identities),
            "distinct original REANA allocations")
    by_n = {n: endpoint_pair(root, n, origin) for n in RESOLUTIONS}
    reference = {str(n): dict(**statistics(grids["endpoint"], name), diagnostics=diagnostics)
                 for n, (grids, diagnostics) in by_n.items()}
    adjacent = {}
    for a, b in zip(RESOLUTIONS, RESOLUTIONS[1:]):
        adjacent[f"{a}_to_{b}"] = {label: difference(by_n[a][0][label], restrict(by_n[b][0][label], a))
                                   for label in ("initial", "endpoint")}
    coarse = RESOLUTIONS[0]
    common = {str(n): restrict(grids["endpoint"], coarse) for n, (grids, _) in by_n.items()}
    return dict(schema=SCHEMA, origin=origin, inspected_levels=reference, adjacent=adjacent,
                finer_pair_at_n8=difference(common["16"], common["32"]),
                common_grid_n8={n: statistics(field, name) for n, field in common.items()},
                physical_C03=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    origin = json.loads((args.inputs / "origin.json").read_bytes())
    record(args.output, analyze(args.inputs, origin))


if __name__ == "__main__":
    main()
