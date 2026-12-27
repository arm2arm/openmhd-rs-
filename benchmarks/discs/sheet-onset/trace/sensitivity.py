#!/usr/bin/env python3
"""Reweight stored pressure and stress samples without changing the trace verdict."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import compare as trace
from sampling import compare


def review(directory):
    source = (directory.parent/"results.json").read_bytes()
    result = json.loads(source)
    # Checkpoint times are integer keys in memory and string keys in JSON.
    replay = json.loads(json.dumps(trace.review(directory), allow_nan=False))
    trace.require(result == replay and result["transport"] is None, "different trace experiment")
    jobs = json.loads((directory/"provenance.json").read_bytes())["runs"]
    cases = {}
    failed = {"energy": [], "pressure": []}
    for key, (name, mode, cap) in trace.CASES.items():
        lines = trace.d.packet(directory, jobs[key], result["binary"], name, mode, cap, 6, trace=True)
        o = trace.d.o
        rows = [dict(zip(o.COLUMNS, o.cooled.numbers(line, "ROW", len(o.COLUMNS))))
                for line in lines if line.startswith("ROW ")]
        trace.require(len(rows) == 97, "missing trace sample")
        cases[key] = {}
        for span, window in result["cases"][key]["windows"].items():
            start, end = map(int, span.split("-"))
            check = compare(rows[16*start:16*end+1], trace.d.fixed.GAMMA[name], window)
            for limit in check["failed_limits"]:
                failed[limit].append(key+"/"+span)
            cases[key][span] = {method: {k: values[k] for k in ("pressure_error", "residual_over_cooling")}
                                for method, values in check["quadrature"].items()}
    trace.require(sorted(set(failed["energy"]+failed["pressure"])) == result["failed_windows"],
                  "changed trace failure inventory")
    return dict(decision_sha256=sha256(source).hexdigest(), registered_failures=failed,
                passed=result["passed"], transport=result["transport"], cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    print(json.dumps(review(parser.parse_args().rows), indent=2, sort_keys=True, allow_nan=False))
