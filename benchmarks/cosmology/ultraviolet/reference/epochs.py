"""Locate maxima in existing runs. This supplemental reduction adds no gates."""
from hashlib import sha256
import json
from math import log2
from pathlib import Path

from compare import MODES, STEPS, read
from reference import NAMES, need


def peaks(rows, reference, selection):
    maxima = {}
    for i, (actual, expected) in enumerate(zip(rows, reference, strict=True)):
        q = expected["q"]
        need(actual["q"] == q, "epoch")
        if not selection(q):
            continue
        for j, key in enumerate(NAMES):
            norm = expected[key] if j < 2 else 1
            if j >= 8:
                norm = max(reference[0]["u"], abs(expected[key]))
            error = abs(actual[key]-expected[key])/norm
            group = "state" if j < 8 else "integral"
            if group not in maxima or error > maxima[group]["error"]:
                maxima[group] = dict(error=error, q=q, index=i, component=key)
    return maxima


def locate(report, runs):
    result = {}
    for mode in MODES:
        baseline = report["histories"][mode]
        per_level = {}
        for n in STEPS:
            receipt = runs["cases"]["r"][f"rust-{mode}-{n}"]
            body = receipt["progress"]
            need(sha256(body.encode()).hexdigest() == receipt["output_sha256"], "case")
            rows = read(body, n)["rows"]
            before = peaks(rows, baseline["rows"], lambda q: q >= 1)
            after = peaks(rows, baseline["rows"], lambda q: q < 1)
            for key in ("state", "integral"):
                whole = baseline["levels"][str(n)]["errors"][key]
                need(max(before[key]["error"], after[key]["error"]) == whole, "closure")
            per_level[n] = dict(dark=before, later=after)
        slopes = {}
        for key in ("state", "integral"):
            a, _, b = [per_level[n]["later"][key]["error"] for n in STEPS[-3:]]
            slopes[key] = .5*log2(a/b)
        result[mode] = dict(levels=per_level, later_slopes=slopes)
    return result


if __name__ == "__main__":
    report = Path("report.json").read_bytes()
    runs = json.loads(Path("runs.json").read_bytes())
    need(sha256(report).hexdigest() == runs["comparison"]["output_sha256"], "report")
    print(json.dumps(locate(json.loads(report), runs), indent=2, sort_keys=True, allow_nan=False))
