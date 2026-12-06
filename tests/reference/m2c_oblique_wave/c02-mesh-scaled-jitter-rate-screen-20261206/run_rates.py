"""Measure initial screened induction rates on matched fixed and rigid catalogs."""

import argparse
import gzip
import json
import os
from pathlib import Path
import subprocess
import time

from evolution_inputs import COMPACT_MESH_SCALED_RESIDUAL, COMPACT_RESIDUAL_CORRECTION, require, sha
from review_evolution import RawLines, header
from review_induction_rates import measure_rates
from review_initial import LOCAL_LIMIT, number


PROFILES = (COMPACT_RESIDUAL_CORRECTION, COMPACT_MESH_SCALED_RESIDUAL)


def file_pin(path):
    data = path.read_bytes()
    return dict(bytes=len(data), sha256=sha(data))


def measure(program, registration, motion):
    origin = registration["origins"][motion]
    path = Path(motion)
    catalog = path / "catalog.txt"
    original = path / "original-initial.gz"
    prior = path / "original-review.json"
    for file, key in ((catalog, "catalog"), (original, "initial"), (prior, "review")):
        require(file_pin(file) == origin[key], "the exact published " + key)
    parent = json.loads(prior.read_bytes())
    original_case = parent["case"]
    native_id = parent["segments"][0]["workflow"] if motion == "rigid" else parent["workflow"]
    require(native_id == origin["original_native_workflow"] and parent["passed"] is True
            and (original_case["n"], original_case["wave"], original_case["mesh"], original_case["motion"])
            == (16, "standing", "jitter", motion), "the registered original standing wave")
    measurements = {}
    invariant = {}
    legacy = {}

    def check_archive(actual, expected):
        require(actual[:4] == expected[:4], "bit-identical archived generator geometry")
        differences = [abs(number(a) - number(b)) for a, b in zip(actual[4:], expected[4:])]
        require(max(differences) <= LOCAL_LIMIT, "initial field within the existing local comparison tolerance")
        legacy["max_field_difference"] = max(legacy["max_field_difference"], max(differences))
        legacy["rows_with_different_field_words"] += int(actual[4:] != expected[4:])

    for profile in PROFILES:
        target = path / profile
        raw, error, document = (target / filename for filename in ("stdout.raw", "stderr.txt", "receipt.json"))
        if motion == "rigid" and profile == COMPACT_RESIDUAL_CORRECTION:
            reused = registration["reused_rigid_residual"]["files"]
            require(all(file_pin(item) == reused[item.name] for item in (raw, error, document)),
                    "the successful original probe is reused byte for byte")
            receipt = json.loads(document.read_bytes())
        else:
            target.mkdir()
            args = [str(program), "induction-" + profile, "standing", str(catalog.resolve()),
                    str(registration["threads"])]
            started = time.monotonic()
            rc, timed_out = None, False
            with raw.open("xb") as out, error.open("xb") as err:
                try:
                    native = subprocess.run(args, stdout=out, stderr=err, timeout=registration["seconds_per_run"])
                    rc = native.returncode
                except subprocess.TimeoutExpired:
                    timed_out = True
            receipt = dict(profile=profile, returncode=rc, timed_out=timed_out,
                           seconds=time.monotonic()-started, stdout=file_pin(raw), stderr=file_pin(error))
            document.write_text(json.dumps(receipt,sort_keys=True,indent=2)+chr(10))
        require(receipt["returncode"] == 0 and not receipt["timed_out"],
                "the native initial diagnostic must finish within its time bound")
        legacy.update(max_field_difference=0., rows_with_different_field_words=0)
        case = dict(original_case, face_reconstruction=profile, threads=registration["threads"])
        with gzip.open(original, "rb") as base, raw.open("rb") as computed:
            archive, observed = RawLines(base), RawLines(computed)
            header(archive.line(), original_case, 1)
            rates = measure_rates(observed, archive, case, parent, 1, check_initial=check_archive)
            require(not observed.line() and not archive.line()
                    and observed.size == receipt["stdout"]["bytes"]
                    and observed.hash.hexdigest() == receipt["stdout"]["sha256"],
                    "the complete original initial snapshot and native rate rows")
        measurements[profile] = dict(receipt=receipt, rates=rates, archived_initial_comparison=dict(legacy))
        rows = (line.split() for line in raw.read_bytes().splitlines() if line.startswith(b"RATE_CELL "))
        invariant[profile] = [row[:18] + row[21:24] for row in rows]
    require(invariant[PROFILES[0]] == invariant[PROFILES[1]] and len(invariant[PROFILES[0]]) == 4096,
            "both probes must match the initial field, geometry rate, raw rate and finite-volume target")
    return dict(measurements=measurements, same_nonprojection_words=True, original=origin)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program",type=Path)
    args = parser.parse_args()
    program = args.program.resolve(strict=True)
    registration = json.loads(Path("registration.json").read_bytes())
    require(file_pin(program)["sha256"] == registration["program_sha256"], "the original verified Newton binary")
    cpus = sorted(os.sched_getaffinity(0))
    require(len(cpus) >= registration["threads"], "two CPUs available for a bounded diagnostic")
    os.sched_setaffinity(0, set(cpus[:registration["threads"]]))
    result={label:measure(program,registration,label) for label in ("rigid","fixed")}
    print(json.dumps(dict(registration=registration,results=result,full_period_evaluated=False),
                     sort_keys=True,indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
