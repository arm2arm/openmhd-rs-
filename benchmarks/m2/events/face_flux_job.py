"""Run one committed selector or one surface reference with retained input identities."""

import hashlib
import inspect
import json
import sys
import traceback
import unittest
from pathlib import Path

from s20_reference import encode


def sha(data):
    return hashlib.sha256(data).hexdigest()


def execute(job, log):
    sources = {
        "s20_reference.py",
        "s20_flux_interval.py",
        "s20_face_flux.py",
        "review_face_flux.py",
        "test_s20_face_flux.py",
        "face_flux_job.py",
    }
    if set(job["sources"]) != sources:
        raise ValueError("source inventory")
    for name in sorted(sources):
        body = Path(name).read_bytes()
        if sha(body) != job["sources"][name]:
            raise ValueError("source bytes " + name)
        compile(body, name, "exec")
    from review_face_flux import review
    from s20_face_flux import snapshots
    from test_s20_face_flux import SurfaceFluxTests

    methods = sorted(
        n
        for n, f in vars(SurfaceFluxTests).items()
        if n.startswith("test_") and inspect.isfunction(f)
    )
    if methods != job["selectors"]:
        raise ValueError("direct registered controls")
    if job["role"] == "import":
        return {"passed": True, "methods_executed": 0, "paths_compiled": len(sources)}
    if job["role"] == "test":
        if job["selector"] not in methods:
            raise ValueError("unknown selector")
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(
            unittest.TestSuite([SurfaceFluxTests(job["selector"])])
        )
        return {
            "passed": result.testsRun == 1
            and result.wasSuccessful()
            and not result.skipped
            and not result.expectedFailures
            and not result.unexpectedSuccesses,
            "methods_executed": result.testsRun,
            "errors": len(result.errors),
            "failures": len(result.failures),
            "skips": len(result.skipped),
            "expected_failures": len(result.expectedFailures),
            "unexpected_successes": len(result.unexpectedSuccesses),
        }
    if job["role"] != "surface" or set(job["inputs"]) != {
        "literal.json",
        "certificate.json",
        "area.json",
    }:
        raise ValueError("original case inventory")
    args = {}
    for name, expected in job["inputs"].items():
        b = Path(name).read_bytes()
        if sha(b) != expected:
            raise ValueError("original scientific input " + name)
        args[name] = json.loads(b)
    area = args["area.json"]
    cert = args["certificate.json"]
    if (
        area["presence_certificate_sha256"] != job["inputs"]["certificate.json"]
        or area["payload_sha256"] != job["inputs"]["literal.json"]
        or area["pair"] != cert["pair"]
        or area["image"] != cert["image"]
        or area["schema"] != "s20-de-time-integrated-area-v1"
    ):
        raise ValueError("registered geometry origin")
    result = snapshots(args["literal.json"], cert)
    result["original_inputs"] = job["inputs"]
    body = encode(result)
    Path("surface.json").write_bytes(body)
    comparison = review(args["literal.json"], cert, result)
    comparison["surface_sha256"] = sha(body)
    independent = encode(comparison)
    Path("comparison.json").write_bytes(independent)
    return {
        "passed": comparison["passed"],
        "methods_executed": 0,
        "surface_sha256": sha(body),
        "comparison_sha256": sha(independent),
    }


def main():
    job = json.loads(Path("job.json").read_bytes())
    with Path("job.log").open("x") as log:
        try:
            result = execute(job, log)
        except Exception as e:  # noqa: BLE001 — retain the original workflow failure and traceback.
            traceback.print_exc(file=log)
            result = {"passed": False, "error_type": type(e).__name__}
    if job["role"] == "surface":
        for name in ("surface.json", "comparison.json"):
            if not Path(name).exists():
                Path(name).write_bytes(
                    encode({"error": result.get("error_type", "failed")})
                )
    Path("witness.json").write_bytes(
        encode(
            {
                **result,
                "job": job,
                "runtime": sys.version,
                "log_sha256": sha(Path("job.log").read_bytes()),
            }
        )
    )


if __name__ == "__main__":
    main()
