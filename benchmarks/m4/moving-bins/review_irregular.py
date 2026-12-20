"""Audit the measured geometry and state of each independently moved generator."""
import gzip
import json
import math
from fractions import Fraction
from pathlib import Path
import sys
import zipfile

import numpy as np
import archive
import review


def _rounded_product_sum(x, y, z):
    """Round x*y+z once on Python versions without math.fma."""
    return float(Fraction(x)*Fraction(y) + Fraction(z))


def volume_mean(volume, field):
    """Use the archived fused accumulation order, independent of CPU dispatch."""
    fma = getattr(math, "fma", _rounded_product_sum)
    means = []
    for weights, vectors in zip(volume, field, strict=True):
        mean = [0., 0., 0.]
        for weight, vector in zip(weights, vectors, strict=True):
            for k, value in enumerate(vector):
                mean[k] = fma(float(weight), float(value), mean[k])
        means.append(mean)
    return np.array(means)


def measure(job, raw, uid, seconds):
    rows = raw.splitlines(keepends=True)
    ticks = [row for row in rows if row.startswith(b"TICK ")]
    states = [row for row in rows if row.startswith(b"CELL ")]
    n = job["n"]**3
    steps = job["count"]
    review.require(len(rows) == len(ticks)+len(states) and len(states) == (steps+1)*n,
                   "all synchronized frames")
    remaining = n
    for row in rows:
        if remaining:
            review.require(row.startswith(b"CELL ") and len(row.split()) == 23,
                           "missing synchronized frame")
            remaining -= 1
        else:
            fields = row.split()
            review.require(fields[0] == b"TICK" and len(fields) == 21, "unexpected frame")
            if fields[2] == fields[3]:
                remaining = n
    review.require(remaining == 0, "unfinished synchronized frame")
    history = np.array([r.split()[2:] for r in states], float).reshape(steps+1, n, 21)
    ids = np.array([r.split()[1] for r in states]).reshape(steps+1, n)
    review.require(np.all(ids == ids[0]) and np.isfinite(history).all()
                   and np.all(history[:, :, 3:6] > 0), "valid owner history")
    trace = b"".join(ticks+states[-n:])
    report, catalog, _ = review.measure(trace, job, uid, seconds)
    report["trace"] = review.sha(raw)
    boost = np.array([1., -0.5, 0.25]) if job["chart"] == "boost" else np.zeros(3)
    dt = job["end"]/steps
    w = history[1:, :, 18:21]-boost
    offset = np.diff(history[:, :, :3], axis=0)-dt*w
    old = history[:-1]
    correction = np.linalg.norm(w-old[:, :, 6:9], axis=2)
    ratio = correction/np.sqrt((5./3.)*old[:, :, 5]/old[:, :, 4])
    b0 = np.array([0.125, -0.0625, 0.25])
    volume = history[:, :, 3]
    b = history[:, :, 9:12]
    average = volume_mean(volume, b)
    report.update(path_error=float(abs(offset).max()), correction_max=float(ratio.max()),
                  mean_error=float(np.linalg.norm(average-b0, axis=1).max()/np.linalg.norm(b0)),
                  volume_change=float(abs(volume[-1]-volume[0]).max()),
                  density_change=float(abs(history[-1, :, 4]-history[0, :, 4]).max()),
                  field_change=float(abs(b[-1]-b[0]).max()),
                  velocity_range=np.ptp(w, axis=1).tolist(),
                  volume_closure=float(abs(volume.sum(axis=1)-1.).max()))
    report["checks"].update(path=report["path_error"] <= 1e-12,
                            lloyd=1e-4 < report["correction_max"] <= 0.1+1e-11,
                            mean=report["mean_error"] <= 1e-9,
                            volumes=report["volume_closure"] <= 1e-12,
                            evolution=min(report[x+"_change"] for x in ("density", "volume", "field")) > 1e-10)
    return report, catalog, history


def evaluate(pin, load):
    cases, arrays = {}, {}
    catalog = []
    for mode, chart in [("mixed","rest"), ("resume","rest"), ("equal","rest"), ("mixed","boost")]:
        job = dict(**pin, problem="irregular", mode=mode, n=4, threads=8,
                   end=2**-18, count=4, chart=chart)
        name = mode+"-"+chart
        raw, uid, seconds = load(job, name)
        report, ids, c = measure(job, raw, uid, seconds)
        if not catalog:
            catalog = ids
        review.require(catalog == ids, "owner order")
        cases[name] = report
        arrays[name] = c
    tests = {key:all(case["checks"].values()) for key, case in cases.items()}
    m = arrays["mixed-rest"]
    drift = np.max(abs(m[:, :, :12]-arrays["mixed-boost"][:, :, :12]), axis=(0, 1))
    diff = float(abs(m[:, :, 4:12]-arrays["equal-rest"][:, :, 4:12]).max())
    tests["restart"] = cases["mixed-rest"]["trace"] == cases["resume-rest"]["trace"]
    tests["boost"] = bool(max(drift[:9]) <= 1e-8 and max(drift[9:]) <= 1e-9)
    tests["equal"] = diff <= 0.005
    result = dict(**pin, cases=cases, tests=tests, passed=all(tests.values()),
                  boost=drift.tolist(), max_clock_difference=diff)
    return result


def export(root, dest):
    pin = review.release(root)
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest/"irregular.zip", "w") as output:
        def load(job, name):
            raw, uid, seconds = review.raw_case(root, job, "irregular-"+name+"-4")
            output.writestr(zipfile.ZipInfo(name+".gz"), gzip.compress(raw, mtime=0))
            return raw, uid, seconds
        result = evaluate(pin, load)
    (dest/"irregular.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")


def replay(dest):
    old = review.read(dest/"irregular.json")
    pin = {k:old[k] for k in ("parent", "source", "binary_sha256", "math_sha256", "script")}
    with zipfile.ZipFile(dest/"irregular.zip") as data:
        review.require(sorted(data.namelist()) == sorted(k+".gz" for k in old["cases"]), "all streams")
        def load(job, name):
            record = old["cases"][name]
            raw = gzip.decompress(data.read(name+".gz"))
            review.require(review.sha(raw) == record["trace"], "raw trace hash")
            return raw, record["workflow"], record["seconds"]
        result = evaluate(pin, load)
    review.require(archive.compare(old, result), "irregular verdict changed")
    print(result["tests"])
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("usage: review_irregular.py EVIDENCE [REANA_RESULTS_TO_EXPORT]")
    dest = Path(sys.argv[1])
    if len(sys.argv) == 3:
        export(Path(sys.argv[2]), dest)
    replay(dest)
