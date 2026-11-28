"""Run one space/time reference control or one complete transient-face measurement."""

import gzip
import hashlib
import inspect
import io
import json
import sys
import traceback
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from s20_reference import encode, need

SOURCES = {
    "s20_reference.py",
    "s20_area.py",
    "s20_flux_interval.py",
    "s20_face_flux.py",
    "review_face_flux.py",
    "s20_contact_clock.py",
    "s20_event_flux.py",
    "review_event_flux.py",
    "test_s20_event_flux.py",
    "event_flux_job.py",
}
INPUTS = {
    "literal.json",
    "certificate.json",
    "area.json",
    "mass.json",
    "surface.json",
    "comparison.json",
}
PART_BYTES = 640000
MAX_PARTS = 8


def sha(data):
    return hashlib.sha256(data).hexdigest()


def part(i):
    return f"ledger.part{i:04d}"


def pack(document):
    raw = encode(document)
    out = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", fileobj=out, mtime=0, compresslevel=6
    ) as stream:
        stream.write(raw)
    blob = out.getvalue()
    need(
        len(blob) <= PART_BYTES * MAX_PARTS,
        "complete space/time ledger exceeds declared transfer limit",
    )
    parts = {}
    for i, start in enumerate(range(0, len(blob), PART_BYTES)):
        data = blob[start : start + PART_BYTES]
        path = part(i)
        Path(path).write_bytes(data)
        parts[path] = {"bytes": len(data), "sha256": sha(data)}
    return {
        "raw_sha256": sha(raw),
        "raw_bytes": len(raw),
        "gzip_sha256": sha(blob),
        "gzip_bytes": len(blob),
        "parts": parts,
    }


def execute(job, log):
    need(
        set(job["sources"]) == SOURCES
        and job["schema"] == "openmhd-s20-space-time-job-v1",
        "job source inventory",
    )
    for name in sorted(SOURCES):
        data = Path(name).read_bytes()
        need(sha(data) == job["sources"][name], "source identity " + name)
        compile(data, name, "exec")
    from review_event_flux import compare
    from s20_contact_clock import Contact
    from s20_event_flux import compare_instantaneous_inputs, reference
    from test_s20_event_flux import EventFluxTests

    selectors = sorted(
        n
        for n, m in vars(EventFluxTests).items()
        if n.startswith("test_") and inspect.isfunction(m)
    )
    need(job["selectors"] == selectors, "original direct controls")
    if job["role"] == "import":
        return {"passed": True, "paths_compiled": len(SOURCES), "methods_executed": 0}
    if job["role"] == "test":
        sel = job["selector"]
        need(sel in selectors, "one registered method")
        tests = unittest.TextTestRunner(stream=log, verbosity=2).run(
            unittest.TestSuite([EventFluxTests(sel)])
        )
        return {
            "passed": tests.testsRun == 1
            and tests.wasSuccessful()
            and not tests.skipped
            and not tests.expectedFailures
            and not tests.unexpectedSuccesses,
            "methods_executed": tests.testsRun,
            "failures": len(tests.failures),
            "errors": len(tests.errors),
            "skips": len(tests.skipped),
            "unexpected_successes": len(tests.unexpectedSuccesses),
            "expected_failures": len(tests.expectedFailures),
        }
    need(
        job["role"] == "exchange" and set(job["inputs"]) == INPUTS,
        "all original physical inputs",
    )
    data = {}
    for name in INPUTS:
        raw = Path(name).read_bytes()
        need(sha(raw) == job["inputs"][name], "original physical input " + name)
        data[name] = json.loads(raw)
    literal, cert, area, mass, surface, comparison = (
        data[n + ".json"]
        for n in ("literal", "certificate", "area", "mass", "surface", "comparison")
    )
    need(
        surface["schema"] == "s20-instantaneous-surface-flux-v1"
        and comparison["schema"] == "s20-instantaneous-surface-comparison-v1"
        and comparison["passed"] is True
        and comparison["surface_sha256"] == job["inputs"]["surface.json"]
        and surface["literal_sha256"]
        == comparison["literal_sha256"]
        == job["inputs"]["literal.json"]
        and surface["original_inputs"]
        == {
            n: job["inputs"][n]
            for n in ("literal.json", "certificate.json", "area.json")
        }
        and surface["pair"] == cert["pair"]
        and surface["image"] == cert["image"],
        "actual prior instantaneous measurements",
    )
    need(
        job["workers"] == 4 and type(job["workers"]) is int,
        "four allocated reference workers",
    )
    with ProcessPoolExecutor(max_workers=job["workers"]) as pool:
        result = reference(literal, cert, area, mass, pool)
        checks = compare_instantaneous_inputs(
            Contact(literal, cert, result["decimal_digits"]), surface
        )
        need(
            checks == 3 * 46, "45 physical quantities and area at three original times"
        )
        checked = compare(literal, cert, result, pool)
    return {
        "passed": result["relative_reference_passed"] and checked["passed"],
        "methods_executed": 0,
        "reference_ok": result["relative_reference_passed"],
        "gaussian_ok": checked["passed"],
        "relative_issues": result["relative_issues"],
        "snapshot_checks": checks,
        "ledger": pack({"reference": result, "comparison": checked}),
    }


def main():
    job = json.loads(Path("job.json").read_bytes())
    with Path("job.log").open("x") as log:
        try:
            value = execute(job, log)
        except Exception as exc:  # noqa: BLE001 — retain the actual error in the workflow evidence.
            traceback.print_exc(file=log)
            value = {"passed": False, "error_type": type(exc).__name__}
    if job["role"] == "exchange":
        for i in range(MAX_PARTS):
            p = Path(part(i))
            if not p.exists():
                p.write_bytes(b"")
    Path("witness.json").write_bytes(
        encode(
            {
                **value,
                "job": job,
                "runtime": sys.version,
                "log_sha256": sha(Path("job.log").read_bytes()),
            }
        )
    )


if __name__ == "__main__":
    main()
