"""Apply the registered exact-gas tests to all moving-bin wave and shock streams."""
import gzip
import json
from pathlib import Path
import sys
import zipfile

import numpy as np
import archive
import review

REFERENCE = Path(__file__).resolve().parents[2] / "m2/planar-motion"
sys.path.insert(0, str(REFERENCE))
import compare


class PlanarRows:
    """Give the original independent reducer just the physical records it expects."""
    def __init__(self, rows):
        self.payload = gzip.compress(b"".join(rows), mtime=0)

    def read_bytes(self):
        return self.payload


def audit(raw, problem, mode, n):
    rows = raw.splitlines(keepends=True)
    physical = PlanarRows(r for r in rows if not r.startswith(b"bins "))
    counters = [r.split()[1:] for r in rows if r.startswith(b"bins ")]
    w = np.array(counters, dtype=np.int64)
    review.require(w.shape == (8*n, 5) and np.array_equal(w[:, 0], np.arange(1, 8*n+1)),
                   "incomplete clock history")
    mixed = mode != "equal"
    review.require(np.all(w[:, 1] == (24 if mixed else 16)*n)
                   and np.all(w[:, 2] == (64 if mixed else 0))
                   and np.all(w[:, 3] > 0) and np.all((w[:, 4] > 0) == mixed)
                   and np.all((0 <= w[:, 4]) & (w[:, 4] <= 16*n)), "clock accounting")
    data = compare.measure(physical, problem, n)
    data.update(commits=int(w[:, 1].sum()), mixed_faces=int(w[:, 2].sum()),
                solves=int(w[:, 3].sum()), max_pending=int(w[:, 4].max()))
    return data


def evaluate(pin, load):
    cases, checks = {}, {}
    for problem in ("wave", "sod"):
        for mode in ("mixed", "equal", "resume"):
            ladder = []
            for n in ((16,) if mode == "resume" else (16, 32, 64)):
                name = f"{problem}-{mode}-{n}"
                job = dict(**pin, problem=problem, mode=mode, n=n, threads=4)
                raw, uid, seconds = load(job, name)
                row = audit(raw, problem, mode, n)
                cases[name] = dict(workflow=uid, trace=review.sha(raw), seconds=seconds, **row)
                checks[name] = bool(row["max_gcl"] <= 1e-12 and row["max_field_error"] <= 1e-10)
                ladder.append(row["relative_l1"])
            if mode == "resume":
                checks[problem+"-restart"] = cases[name]["trace"] == cases[problem+"-mixed-16"]["trace"]
                continue
            checks[problem+"-"+mode+"-refinement"] = bool(ladder[0] > ladder[1] > ladder[2])
            accuracy = ladder[-1] < (0.001 if problem == "wave" else 0.05)
            offset = (64*(row["peak"]-row["exact_peak"]) if problem == "wave"
                      else row["shock_error_in_h"])
            checks[problem+"-"+mode+"-endpoint"] = bool(accuracy and abs(offset) <= 1.)
    return dict(**pin, reference=review.digest(REFERENCE/"compare.py"), cases=cases, checks=checks,
                passed=all(checks.values()))


def export(root, dest):
    pin = review.release(root, "run_planar.py")
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest/"planar.zip", "w") as data:
        def load(job, name):
            argv = [job["problem"], str(job["n"]), "lloyd-"+job["mode"], str(job["threads"])]
            raw, uid, seconds = review.raw_case(root, job, name, argv)
            data.writestr(zipfile.ZipInfo(name+".gz"), gzip.compress(raw, mtime=0))
            return raw, uid, seconds
        output = evaluate(pin, load)
    (dest/"planar.json").write_text(json.dumps(output, indent=2, allow_nan=False)+"\n")


def replay(dest):
    old = review.read(dest/"planar.json")
    pin = {k:old[k] for k in ("parent", "source", "binary_sha256", "math_sha256", "script")}
    with zipfile.ZipFile(dest/"planar.zip") as data:
        review.require(sorted(data.namelist()) == sorted(k+".gz" for k in old["cases"]), "all streams")
        def load(job, name):
            r = old["cases"][name]
            raw = gzip.decompress(data.read(name+".gz"))
            review.require(review.sha(raw) == r["trace"], "raw trace hash")
            return raw, r["workflow"], r["seconds"]
        result = evaluate(pin, load)
    review.require(archive.compare(old, result), "planar verdict changed")
    print(sum(result["checks"].values()), "of", len(result["checks"]), "checks passed")
    for name, row in result["cases"].items():
        print(name, row["relative_l1"], row.get("shock_error_in_h", row.get("peak")))
    if not result["passed"]:
        print([k for k, v in result["checks"].items() if not v])
        raise SystemExit(1)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("usage: review_planar.py EVIDENCE [REANA_RESULTS_TO_EXPORT]")
    dest = Path(sys.argv[1])
    if len(sys.argv) == 3:
        export(Path(sys.argv[2]), dest)
    replay(dest)
