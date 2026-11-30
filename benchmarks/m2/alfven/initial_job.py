"""REANA entry point for the immutable C02 initialization comparisons."""
import contextlib
import gzip
import hashlib
import json
from pathlib import Path
import sys
import traceback
import unittest

SOURCES = {
    "initial_job.py", "initial_geometry.py", "review_initial.py", "test_initial_wave.py",
    "fixed_mesh.py", "native_case.py", "oblique_wave.py", "fourier_cell.py",
    "galaxy_geometry3_general_reference.py", "galaxy_geometry3_general_fixtures.py",
    "galaxy_geometry3_general_bridge.py", "galaxy_geometry3_reference.py",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def run(job, log):
    if set(job["sources"]) != SOURCES:
        raise ValueError("source inventory")
    for name, digest in job["sources"].items():
        body = Path(name).read_bytes()
        if sha(body) != digest:
            raise ValueError("changed source " + name)
        compile(body, name, "exec")
    inputs = {}
    for name, meta in job["inputs"].items():
        body = Path(name).read_bytes()
        if {"bytes": len(body), "sha256": sha(body)} != meta:
            raise ValueError("changed job input " + name)
        inputs[name] = body

    from initial_geometry import reference, require
    from review_initial import compare
    from test_initial_wave import InitialWaveTests

    selectors = sorted(name for name, func in vars(InitialWaveTests).items()
                       if name.startswith("test_") and callable(func))
    role = job["role"]
    result = dict(job=job, selectors=selectors, methods=0, passed=False)
    if role == "import":
        require(not inputs, "import-only inputs")
    elif role == "test":
        selector = job["selector"]
        require(selector in selectors, "direct method selector")
        test = unittest.TextTestRunner(stream=log, verbosity=2).run(InitialWaveTests(selector))
        result.update(methods=test.testsRun, failures=len(test.failures), errors=len(test.errors),
                      skips=len(test.skipped), xfails=len(test.expectedFailures), xpasses=len(test.unexpectedSuccesses))
        if test.testsRun != 1 or not test.wasSuccessful() or test.skipped or test.expectedFailures:
            return result
    elif role == "geometry":
        mesh, n = job["mesh"], job["n"]
        receipt = json.loads(inputs["catalog.json"])
        require(receipt["catalog_sha256"] == sha(inputs["catalog.txt"]) and receipt["owners"] == n**3
                and receipt["mesh"] == mesh and receipt["n"] == n, "mesh generation receipt")
        original, measured = None, None
        if mesh == "jitter":
            original = inputs["g02-input.json"]
            measured = gzip.decompress(inputs["g02-reference.json.gz"])
            require(sha(original) == receipt["g02_input_sha256"] == job["g02"]["input"]
                    and sha(measured) == job["g02"]["reference"], "retained G02 inputs")
        geometry = reference(mesh, n, inputs["catalog.txt"], original, measured, job["threads"])
        raw = encode(geometry)
        packed = gzip.compress(raw, compresslevel=6, mtime=0)
        parts = {}
        for i, start in enumerate(range(0, len(packed), 600_000)):
            name = f"geometry.part{i:04d}"
            part = packed[start:start + 600_000]
            with Path(name).open("xb") as out:
                out.write(part)
            parts[name] = dict(bytes=len(part), sha256=sha(part))
        result.update(parts=parts, raw_sha256=sha(raw), compressed_sha256=sha(packed), cells=len(geometry["cells"]), faces=geometry["faces"])
    elif role == "compare":
        acquisition = json.loads(inputs["native-acquisition.json"])
        native = json.loads(inputs["native-result.json"])
        geometry = json.loads(inputs["geometry-result.json"])
        case = json.loads(inputs["native-case.json"])
        raw = gzip.decompress(inputs["native.gz"])
        ref_raw = gzip.decompress(inputs["geometry.gz"])
        ref = json.loads(ref_raw)
        require(acquisition["complete"] is True and acquisition["uuid"] == job["native_uuid"]
                and acquisition["parent"] == job["build"] == case["build"] and native["returncode"] == 0
                and native["timed_out"] is False and acquisition["result"] == sha(inputs["native-result.json"])
                and sha(inputs["native.gz"]) == acquisition["compressed_sha256"]
                and sha(raw) == native["stdout_sha256"] == acquisition["raw_sha256"]
                and len(raw) == native["native_stdout_bytes"] and native["case"] == case
                and case["source"] == job["native_source"] and case["args"] == ["initial", job["wave"], "catalog.txt", str(job["threads"])],
                "native output origin")
        require(geometry["passed"] is True and geometry["job"]["role"] == "geometry" and geometry["job"]["sources"] == job["sources"]
                and geometry["compressed_sha256"] == sha(inputs["geometry.gz"]) and geometry["raw_sha256"] == sha(ref_raw)
                and case["catalog_sha256"] == ref["catalog_sha256"] == job["catalog"]
                and case["mesh"] == ref["mesh"] == job["mesh"] and case["n"] == ref["n"] == job["n"]
                and case["wave"] == job["wave"], "independent field and physical geometry origins")
        result["comparison"] = compare(raw, ref, job["wave"], job["threads"])
    else:
        raise ValueError("unknown C02 role")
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
    result["log_sha256"] = sha(Path("job.log").read_bytes())
    result["python"] = sys.version
    with Path("result.json").open("xb") as out:
        out.write(encode(result))
