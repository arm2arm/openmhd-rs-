"""Run one immutable C02 or F01 analytic-reference preflight, control, or fixture."""

import contextlib
import hashlib
import inspect
import json
import platform
import sys
import traceback
import unittest
from pathlib import Path

COMMON_SOURCES = {
    "reference_job.py",
    "reference_case.py",
    "fourier_cell.py",
}


def encode(value):
    return (
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode()


def run(job, log):
    files = job["files"]
    profile = job.get("profile", "C02")
    if profile == "C02":
        science, tests = "oblique_wave.py", "test_oblique_wave.py"
    elif profile == "F01":
        science, tests = "one_box.py", "test_one_box.py"
    else:
        raise ValueError("unknown science profile")
    if set(files) != COMMON_SOURCES | {science, tests}:
        raise ValueError("source inventory")
    for name, digest in files.items():
        body = Path(name).read_bytes()
        if hashlib.sha256(body).hexdigest() != digest:
            raise ValueError("source digest " + name)
        compile(body, name, "exec")
    from reference_case import compute
    if profile == "C02":
        from test_oblique_wave import ObliqueWaveReferenceTests as control_class
    else:
        from test_one_box import OneBoxReferenceTests as control_class

    methods = sorted(
        name
        for name, item in vars(control_class).items()
        if name.startswith("test_") and inspect.isfunction(item)
    )
    if methods != job["methods"]:
        raise ValueError("direct method inventory")
    role = job["role"]
    evidence = {"methods_executed": 0}
    if role == "import":
        evidence["paths_compiled"] = len(files)
    elif role == "control":
        selector = job["selector"]
        if selector not in methods:
            raise ValueError("unknown method")
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(
            control_class(selector)
        )
        evidence.update(
            methods_executed=result.testsRun,
            errors=len(result.errors),
            failures=len(result.failures),
            expected_failures=len(result.expectedFailures),
            unexpected_successes=len(result.unexpectedSuccesses),
            skips=len(result.skipped),
        )
        if (
            result.testsRun != 1
            or not result.wasSuccessful()
            or result.expectedFailures
            or result.skipped
        ):
            return evidence, False
    elif role == "fixture":
        data = encode(compute(job["wave" if profile == "C02" else "case"]))
        with Path("reference.json").open("xb") as handle:
            handle.write(data)
        evidence.update(
            output_bytes=len(data), output_sha256=hashlib.sha256(data).hexdigest()
        )
    else:
        raise ValueError("unknown reference job")
    return evidence, True


def main():
    job = json.loads(Path("job.json").read_bytes())
    witness = {
        "job": job,
        "python": sys.version,
        "machine": platform.machine(),
        "passed": False,
    }
    with (
        Path("job.log").open("x") as log,
        contextlib.redirect_stdout(log),
        contextlib.redirect_stderr(log),
    ):
        try:
            evidence, success = run(job, log)
            witness.update(evidence, passed=success)
        except Exception as exc:  # noqa: BLE001 — retain the actual failure in the job artifacts.
            witness["error"] = type(exc).__name__
            traceback.print_exc(file=log)
    if job["role"] == "fixture" and not Path("reference.json").exists():
        Path("reference.json").write_bytes(
            encode({"error": witness.get("error", "failed")})
        )
    witness["log_sha256"] = hashlib.sha256(Path("job.log").read_bytes()).hexdigest()
    Path("witness.json").write_bytes(encode(witness))


if __name__ == "__main__":
    main()
