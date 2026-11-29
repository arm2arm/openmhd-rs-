"""Prepare and verify one C02 wave catalog or run one independent input control on REANA."""
import contextlib
import gzip
import hashlib
import json
from pathlib import Path
import time
import traceback
import unittest


SOURCES = {"evolution_input_job.py", "evolution_inputs.py", "test_evolution_inputs.py"}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def execute(job, log):
    if job["sources"].keys() != SOURCES:
        raise ValueError("incomplete source inventory")
    for name, expected in job["sources"].items():
        body = Path(name).read_bytes()
        if digest(body) != expected:
            raise ValueError("changed source " + name)
        compile(body, name, "exec")
    for name, expected in job["inputs"].items():
        body = Path(name).read_bytes()
        if dict(bytes=len(body), sha256=digest(body)) != expected:
            raise ValueError("changed input " + name)

    from evolution_inputs import encode, prepare, prepared_selections, require, verify_selection
    from test_evolution_inputs import EvolutionInputTests

    selectors = sorted(name for name, fn in vars(EvolutionInputTests).items()
                       if name.startswith("test_") and callable(fn))
    require(job["selectors"] == selectors, "resolved controls differ from the frozen source")
    report = dict(job=job, selectors=selectors, methods=0, evolutions=0, passed=False)
    role = job["role"]
    if role == "import":
        require(not job["inputs"], "import-only selection")
    elif role == "test":
        selector = job["selector"]
        require(selector in selectors, "unknown test method")
        suite = unittest.TestSuite([EvolutionInputTests(selector)])
        outcome = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
        report.update(methods=outcome.testsRun, selector=selector,
                      errors=len(outcome.errors), failures=len(outcome.failures),
                      skipped=len(outcome.skipped), expected_failures=len(outcome.expectedFailures),
                      unexpected_successes=len(outcome.unexpectedSuccesses))
        require(outcome.wasSuccessful() and outcome.testsRun == 1
                and not (outcome.skipped or outcome.expectedFailures), "method failed or skipped")
    elif role == "prepare":
        require(set(job["inputs"]) == {"fixed.txt.gz", "fixed.json", "mesh-index.json"}, "original mesh inputs")
        fixed = gzip.decompress(Path("fixed.txt.gz").read_bytes())
        index = Path("mesh-index.json").read_bytes()
        catalog, witness = prepare(fixed, Path("fixed.json").read_bytes(), index, job["n"], job["mesh"], job["motion"])
        require(witness["parent"]["workflow"] == job["original_workflow"], "different original mesh")
        cases = prepared_selections(witness)
        encoded = encode(witness)
        for case in cases:
            verify_selection(case, catalog, encoded, index)
        compressed = gzip.compress(catalog, compresslevel=6, mtime=0)
        parts = {}
        for start in range(0, len(compressed), 600_000):
            name = f"catalog.part{len(parts):04d}"
            part = compressed[start:start+600_000]
            with Path(name).open("xb") as target:
                target.write(part)
            parts[name] = dict(bytes=len(part), sha256=digest(part))
        report.update(catalog=witness, selections=cases, parts=parts,
                      compressed_bytes=len(compressed), compressed_sha256=digest(compressed))
    else:
        raise ValueError("unknown wave input operation")
    report["passed"] = True
    return report


def main():
    job = json.loads(Path("job.json").read_bytes())
    start = time.monotonic()
    with Path("job.log").open("x", encoding="utf-8") as log:
        try:
            with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                result = execute(job, log)
        except Exception as exc:
            traceback.print_exc(file=log)
            result = dict(job=job, passed=False, error=type(exc).__name__, message=str(exc), evolutions=0)
    result.update(seconds=time.monotonic()-start, log_sha256=digest(Path("job.log").read_bytes()))
    with Path("result.json").open("x", encoding="utf-8") as out:
        json.dump(result, out, allow_nan=False, sort_keys=True, indent=2)
        out.write("\n")


if __name__ == "__main__":
    main()
