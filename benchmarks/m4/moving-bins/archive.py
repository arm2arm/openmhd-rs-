"""Preserve and recheck numerical traces without executable or service credentials."""
import gzip
import json
from pathlib import Path
import sys
import zipfile

import numpy as np
import review


def export(root, phase, dest):
    # This first pass requires the original pinned workflow receipts.
    initial = review.evaluate(phase, review.release(root), lambda job, key:review.audit(root, job, key))
    review.require(initial == review.read(root/(phase+".json")), "published verdict")
    dest.mkdir(parents=True, exist_ok=True)
    (dest/(phase+".json")).write_bytes((root/(phase+".json")).read_bytes())
    with zipfile.ZipFile(dest/"traces.zip", "w") as archive:
        for key, row in initial["cases"].items():
            data = (root/("bin-"+key)/"state/outputs/trace.gz").read_bytes()
            review.require(review.sha(gzip.decompress(data)) == row["trace"], "case stream")
            archive.writestr(zipfile.ZipInfo(key+".gz"), data)


def compare(a, b):
    # Summation order can differ between BLAS implementations.
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(compare(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(compare(x, y) for x, y in zip(a, b))
    if isinstance(a, float):
        return np.isclose(a, b, rtol=2e-13, atol=1e-27)
    return a == b


def replay(dest, phase):
    old = review.read(dest/(phase+".json"))
    pin = {k:old[k] for k in ("parent", "source", "binary_sha256", "math_sha256", "script")}
    with zipfile.ZipFile(dest/"traces.zip") as archive:
        review.require(sorted(archive.namelist()) == sorted(k+".gz" for k in old["cases"]), "all streams")
        def load(job, key):
            row = old["cases"][key]
            raw = gzip.decompress(archive.read(key+".gz"))
            review.require(review.sha(raw) == row["trace"], "raw trace hash")
            return review.measure(raw, job, row["workflow"], row["seconds"])
        new = review.evaluate(phase, pin, load)
    review.require(compare(old, new), "the numerical verdict changed")
    print("Reproduced", len(new["cases"]), "traces,", sum(new["tests"].values()),
          "of", len(new["tests"]), "checks passed")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4) or sys.argv[2] not in ("short", "refine"):
        raise SystemExit("usage: archive.py EVIDENCE short|refine [REANA_RESULTS_TO_EXPORT]")
    dest = Path(sys.argv[1])
    phase = sys.argv[2]
    if len(sys.argv) == 4:
        export(Path(sys.argv[3]), phase, dest)
    replay(dest, phase)
