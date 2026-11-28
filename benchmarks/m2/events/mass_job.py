"""Evaluate one frozen analytic mass reference or a single registered test."""

import hashlib
import inspect
import json
import sys
import traceback
import unittest
from pathlib import Path

from s20_reference import encode


def digest(body):
    return hashlib.sha256(body).hexdigest()


def execute(job, log):
    required = {
        "s20_reference.py",
        "s20_area.py",
        "s20_mass.py",
        "test_s20_mass.py",
        "mass_job.py",
    }
    if set(job["sources"]) != required:
        raise ValueError("source inventory")
    for name, expected in job["sources"].items():
        body = Path(name).read_bytes()
        if digest(body) != expected:
            raise ValueError("source digest " + name)
        compile(body, name, "exec")
    from s20_mass import integrate
    from test_s20_mass import TransientMassTests

    methods = sorted(
        n
        for n, item in vars(TransientMassTests).items()
        if n.startswith("test_") and inspect.isfunction(item)
    )
    if job["selectors"] != methods:
        raise ValueError("registered direct selectors")
    if job["role"] == "import":
        return {"passed": True, "methods_executed": 0, "paths_compiled": len(required)}
    if job["role"] == "test":
        if job["selector"] not in methods:
            raise ValueError("unknown test selector")
        r = unittest.TextTestRunner(stream=log, verbosity=2).run(
            TransientMassTests(job["selector"])
        )
        return {
            "passed": r.testsRun == 1
            and r.wasSuccessful()
            and not r.skipped
            and not r.expectedFailures,
            "methods_executed": r.testsRun,
            "errors": len(r.errors),
            "failures": len(r.failures),
            "skips": len(r.skipped),
            "unexpected_successes": len(r.unexpectedSuccesses),
            "expected_failures": len(r.expectedFailures),
        }
    if job["role"] != "mass" or set(job["inputs"]) != {
        "literal.json",
        "certificate.json",
        "area.json",
    }:
        raise ValueError("reference case inventory")
    data = {}
    for name, h in job["inputs"].items():
        body = Path(name).read_bytes()
        if digest(body) != h:
            raise ValueError("original output digest " + name)
        data[name] = json.loads(body)
    area = data["area.json"]
    cert = data["certificate.json"]
    if (
        area["schema"] != "s20-de-time-integrated-area-v1"
        or area["pair"] != cert["pair"]
        or area["image"] != cert["image"]
        or area["payload_sha256"] != job["inputs"]["literal.json"]
        or area["presence_certificate_sha256"] != job["inputs"]["certificate.json"]
    ):
        raise ValueError("original geometry and area")
    result = integrate(data["literal.json"], cert)
    result["original_area_sha256"] = job["inputs"]["area.json"]
    raw = encode(result)
    Path("mass.json").write_bytes(raw)
    return {"passed": True, "methods_executed": 0, "mass_sha256": digest(raw)}


def main():
    job = json.loads(Path("job.json").read_bytes())
    with Path("job.log").open("x") as log:
        try:
            result = execute(job, log)
        except Exception as exc:  # noqa: BLE001 — retain unexpected scientific and infrastructure failures.
            traceback.print_exc(file=log)
            result = {"passed": False, "error_type": type(exc).__name__}
    if job["role"] == "mass" and not Path("mass.json").exists():
        Path("mass.json").write_bytes(
            encode({"error": result.get("error_type", "failed")})
        )
    Path("witness.json").write_bytes(
        encode(
            {
                **result,
                "job": job,
                "runtime": sys.version,
                "log_sha256": digest(Path("job.log").read_bytes()),
            }
        )
    )


if __name__ == "__main__":
    main()
