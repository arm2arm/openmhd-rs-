"""Reduce four immutable CT vortex outputs on two common Cartesian grids."""

from hashlib import sha256
import gzip
import json
import math
import os
from pathlib import Path
import sys

import numpy as np
from reference import EVOLUTION, pin, record
from review_athena_refinement import restrict
from review_c03_fields import ct_endpoint, difference, midplane, statistics
from review_ct_extension import settled_endpoint
from review_initial import BUDGET_LIMIT, require


FIXTURE = "periodic-orszag-tang-v1"
TIMESTAMP = 1.0


def read(path):
    return json.loads(path.read_bytes())


def file_pin(path):
    digest = sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return dict(bytes=size, sha256=digest.hexdigest())


class AuthenticatedTable:
    """Bind the full streaming parse to the original uncompressed table."""

    def __init__(self, stream):
        self.stream = stream
        self.digest = sha256()
        self.size = 0

    def readline(self):
        row = self.stream.readline()
        self.size += len(row)
        self.digest.update(row)
        return row

    def __iter__(self):
        return iter(self.readline, b"")

    def verify(self, expected):
        require(not self.readline() and expected == dict(bytes=self.size, sha256=self.digest.hexdigest()),
                "the complete original native table")


def reana_reference(directory):
    native = read(directory / "native.json")
    review = read(directory / "review.json")
    terminal = read(directory / "terminal.json")
    service = read(directory / "service.json")
    case = native["case"]
    endpoint, initial = (native["snapshots"][label] for label in ("endpoint", "initial"))
    require(service["uuid"] == terminal["id"] and terminal["version"] == 1
            and terminal["status"] == "finished" and service["workflow"] == terminal["workflow"]
            and service["outputs"]["result.json"] == pin((directory / "native.json").read_bytes())
            and service["outputs"]["ct-review.json"] == pin((directory / "review.json").read_bytes())
            and native["schema"] == EVOLUTION and native["applied_input"] == case["input"]
            and native["command"]["returncode"] == 0 and native["command"]["timed_out"] is False
            and review["native_receipt"] == service["outputs"]["result.json"]
            and review["passed"] is True and review["physical_C03"] is False
            and all(review["checks"].values()) and max(review["normalized_material_drift"]) <= BUDGET_LIMIT
            and review["origin"]["selection"] == case and review["origin"]["table"] == initial["table"]
            and initial["time"] == 0. and initial["cycle"] == 0
            and review["time"] == endpoint["time"] == TIMESTAMP and review["cycle"] == endpoint["cycle"],
            "the original completed REANA reference and independent endpoint review")
    return dict(case=case, workflow=terminal["id"], endpoint=endpoint, initial_table=initial["table"],
                diagnostics=review["diagnostics"]["endpoint"], budget=max(review["normalized_material_drift"]))


def restricted(path, entry):
    endpoint, case = entry["endpoint"], entry["case"]
    require(file_pin(path) == endpoint["compressed_table"]
            and endpoint["time"] == TIMESTAMP and endpoint["cycle"] > 0,
            "the closed compressed endpoint at the registered time")
    with gzip.open(path, "rb") as body:
        stream = AuthenticatedTable(body)
        fields, diagnostics = ct_endpoint(stream, case["n"], TIMESTAMP, endpoint["cycle"])
        stream.verify(endpoint["table"])
    require(diagnostics == entry["diagnostics"], "same independent native minima and staggered divergence")
    return {n: restrict(fields, n) for n in (8,16)}


def grid_report(states, anchors, n):
    def pair(left, right):
        first, second = (states[label][n] for label in (left,right))
        observed = difference(first, second)
        a, b = [statistics(data, FIXTURE)["resolved_spectrum"]["magnetic_energy_by_shell"]
                for data in (first,second)]
        return dict(observed_l1=observed, resolved_magnetic_spectral_l1=
                    math.fsum(abs(x-y) for x,y in zip(a,b)))

    spatial = {"32_to_64": pair("32","64"), "64_to_128": pair("64","128")}
    temporal = pair("64","64_half_cfl")
    expected = anchors["common_grids"][str(n)]["observed_l1"]
    observed = spatial["64_to_128"]["observed_l1"]
    require(expected.keys() == observed.keys() and all(math.isclose(expected[k], observed[k], rel_tol=2e-13)
                                                        for k in observed),
            "reproduces the published 64-to-128 reference comparison")
    return dict(spatial=spatial, timestep=temporal, reproduced_fine_pair=True,
                retained_fine_pair_max_difference=max(abs(expected[k]-observed[k]) for k in observed),
                finest_statistics=statistics(states["128"][n], FIXTURE),
                midplanes={label: midplane(states[label][n], FIXTURE) for label in ("32","64","128")})


def main(root, high):
    dispatch = read(root / "dispatch.json")
    source = file_pin(root / "inputs.sha256")
    require(os.environ["SLURM_JOB_ID"] == dispatch["job"] and dispatch["inputs"] == source
            and len(os.sched_getaffinity(0)) == int(os.environ["SLURM_CPUS_PER_TASK"]) == 1
            and np.__version__ == "1.23.5", "same one-core allocation and vetted reference NumPy runtime")
    sources = {"32":root/"n32", "64":root/"n64", "64_half_cfl":root/"n64-half-cfl"}
    levels = {label: reana_reference(path) for label, path in sources.items()}
    closure = read(high / "output/verified.json")
    require(file_pin(high / "output/verified.json") == file_pin(root / "published-high-closure.json"),
            "same pinned native production of the original 128 reference")
    levels["128"] = settled_endpoint(high, closure["selection"], "575")
    cases = {label:entry["case"] for label,entry in levels.items()}
    expected_input = pin((root / "athinput.initial").read_bytes())
    half_cfl_case = (root / "athinput.64-half-cfl").read_bytes()
    base_case = (root / "athinput.initial").read_bytes()
    require(base_case.count(b"cfl_number = 0.25\n") == 1 and base_case.count(b"xorder = 2\n") == 1
            and base_case.replace(b"cfl_number = 0.25\n", b"cfl_number = 0.125\n") == half_cfl_case
            and tuple(cases[k]["n"] for k in ("32","64","128","64_half_cfl")) == (32,64,128,64)
            and all(cases[k]["input"] == expected_input for k in ("32","64","128"))
            and cases["64_half_cfl"]["input"] == pin(half_cfl_case)
            and levels["64"]["initial_table"] == levels["64_half_cfl"]["initial_table"]
            and len({entry["workflow"] for entry in levels.values()}) == 4
            and all(case["fixture"] == FIXTURE and case["target_time"] == "1"
                    and case["flux"] == "hlld" and case["calibration"] is False
                    and case["build"] == cases["128"]["build"] and case["build_workflow"] == cases["128"]["build_workflow"]
                    for case in cases.values()),
            "the three matching reference levels and only the intended half-CFL perturbation")
    states = {}
    for label, entry in levels.items():
        path = (high / "output/evolution" if label == "128" else sources[label]) / "endpoint.tab.gz"
        states[label] = restricted(path, entry)
        print(label, entry["workflow"], entry["endpoint"]["cycle"], flush=True)
    anchors = read(root / "published-fine-pair.json")
    require(anchors["reference"]["workflow"] == levels["64"]["workflow"]
            and anchors["extension"]["workflow"] == levels["128"]["workflow"],
            "both original published fine-pair endpoints")
    record(root / "verification.json", dict(
        schema="m2c-c03-vortex-matched-ct-common-grid-reference-v1", job=dispatch["job"],
        fixture=FIXTURE, time=TIMESTAMP, levels=levels, source=source,
        common_grids={str(n):grid_report(states, anchors, n) for n in (8,16)},
        tolerance_frozen=False, moving_mhd_evolved=False, physical_C03=False,
    ))


if __name__ == "__main__":
    main(*(Path(arg).resolve(strict=True) for arg in sys.argv[1:]))
