"""Run one immutable reference prerequisite, one control, or one full mesh on REANA."""
import contextlib
import hashlib
import json
from pathlib import Path
import resource
import sys
import time
import traceback
import unittest


SOURCES = {
    "jitter_job.py", "jitter_reference.py", "jitter_geometry.py", "test_jitter_reference.py",
    "initial_geometry.py", "fourier_cell.py", "oblique_wave.py", "galaxy_geometry3_general_reference.py",
    "galaxy_geometry3_general_bridge.py", "galaxy_geometry3_reference.py",
}


def sha(body):
    return hashlib.sha256(body).hexdigest()


def run(job, log):
    if set(job["sources"]) != SOURCES:
        raise ValueError("reference source inventory")
    for name, expected in job["sources"].items():
        raw = Path(name).read_bytes()
        if sha(raw) != expected:
            raise ValueError("changed source " + name)
        compile(raw, name, "exec")

    from initial_geometry import require
    from jitter_reference import generate
    from test_jitter_reference import JitterCoverTests

    methods = sorted(k for k, fn in vars(JitterCoverTests).items() if k.startswith("test_") and callable(fn))
    result = dict(job=job, selectors=methods, methods=0, passed=False)
    role = job["role"]
    if role in ("import", "test"):
        require(not job["inputs"], "control input scope")
        if role == "test":
            select = job["selector"]
            require(select in methods, "exact source selector")
            case = JitterCoverTests(select)
            tests = unittest.TextTestRunner(stream=log, verbosity=2).run(case)
            result.update(selector=case.id(), methods=tests.testsRun, errors=len(tests.errors),
                          failures=len(tests.failures), skips=len(tests.skipped),
                          xfails=len(tests.expectedFailures), xpasses=len(tests.unexpectedSuccesses))
            if not (tests.wasSuccessful() and tests.testsRun == 1 and not tests.skipped
                    and not tests.expectedFailures and not tests.unexpectedSuccesses):
                return result
    elif role == "geometry":
        n = job["n"]
        previous = Path("g02-geometry.gz") if n == 8 else None
        parents = {"g02-geometry.gz"} if previous else {"n8-result.json"}
        require(set(job["inputs"]) == {"catalog.txt", "catalog.json"} | parents, "physical input inventory")
        for name, expected in job["inputs"].items():
            body = Path(name).read_bytes()
            require(expected == dict(bytes=len(body), sha256=sha(body)), "changed physical input " + name)
        if previous is None:
            parent = json.loads(Path("n8-result.json").read_bytes())
            require(parent["passed"] is True and parent["job"]["role"] == "geometry" and
                    parent["job"]["sources"] == job["sources"] and parent["job"]["source"] == job["source"] and
                    parent["measurement"]["n"] == 8 and parent["measurement"]["previous_cells_compared"] == 512 and
                    parent["measurement"]["previous_geometry_sha256"] == parent["job"]["inputs"]["g02-geometry.gz"]["sha256"],
                    "original whole N8 G02 comparison")
        receipt = json.loads(Path("catalog.json").read_bytes())
        require(receipt["n"] == n, "released resolution")
        t0 = time.monotonic()
        out = Path("geometry.gz")
        measurement = generate(Path("catalog.txt").read_bytes(), receipt, job["workers"], out, previous)
        result.update(measurement=measurement, seconds=time.monotonic()-t0,
                      parent_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      max_child_peak_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
        parts = {}
        with out.open("rb") as stream:
            for i, block in enumerate(iter(lambda: stream.read(600_000), b"")):
                part = f"geometry.part{i:04d}"
                with Path(part).open("xb") as dest:
                    dest.write(block)
                parts[part] = dict(bytes=len(block), sha256=sha(block))
        result["parts"] = parts
    else:
        raise ValueError("unknown jitter reference role")
    result["passed"] = True
    return result


if __name__ == "__main__":
    job = json.loads(Path("job.json").read_bytes())
    with Path("job.log").open("x") as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        try:
            result = run(job, log)
        except Exception as exc:
            traceback.print_exc(file=log)
            result = dict(job=job, passed=False, error_type=type(exc).__name__, message=str(exc))
    result.update(log_sha256=sha(Path("job.log").read_bytes()), python=sys.version)
    with Path("result.json").open("x") as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False, indent=2)
        stream.write("\n")
