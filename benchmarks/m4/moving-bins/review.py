"""Verify the frozen release, complete REANA receipts and independent cell checks."""
from pathlib import Path
import gzip
import hashlib
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent


def outputs(folder):
    # Only export needs the staging, manifest and download receipt reader.
    import_path = str(HERE.parents[1] / "m2/c03/recovery")
    if import_path not in sys.path:
        sys.path.insert(0, import_path)
    from reduce import outputs as verified_outputs
    return verified_outputs(folder)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024**2), b""):
            h.update(chunk)
    return h.hexdigest()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def build_dir(root):
    return root / ("motion-release" if (root/"motion-release").is_dir() else "motion-build")


def release(root, script="run_case.py"):
    folder = build_dir(root)
    out, uid = outputs(folder)
    out = out / "outputs"
    b = read(out / "build.json")
    require(b["passed"] and b["source"] == read(folder/"stage/snapshot.json")["source_revision"]
            and b["snapshot"] == digest(folder/"stage/snapshot.json")
            and b["runtime"] == digest(out/"runtime.json")
            and all(c["status"] == 0 and c["sha"] == digest(out/f"log{i}.txt")
                    for i, c in enumerate(b["commands"])), "release commands")
    require(digest(out/"moving.gz") == b["compressed"]
            and sha(gzip.decompress((out/"moving.gz").read_bytes())) == b["binary_sha256"],
            "release executable")
    return dict(parent=uid, source=b["source"], binary_sha256=b["binary_sha256"],
                math_sha256=b["math_sha256"], script=digest(HERE/script))


def raw_case(root, job, key, args=None):
    folder = root / ("bin-" + key)
    out, uid = outputs(folder)
    r = read(out / "run.json")
    stage = folder / "stage"
    if args is None:
        args = [str(job[k]) for k in ("problem", "mode", "n", "end", "count", "chart", "threads")]
    require(r["case"] == job == read(stage/"case.json") and r["status"] == 0
            and r["args"] == args
            and not r["stderr"] and digest(stage/"case.py") == job["script"]
            and sha(gzip.decompress((stage/"moving.gz").read_bytes())) == job["binary_sha256"]
            and sha(gzip.decompress((stage/"runtime.gz").read_bytes())) == job["math_sha256"],
            "bound evolution")
    raw = gzip.decompress((out/"trace.gz").read_bytes())
    require(sha(raw) == r["trace"] and digest(out/"trace.gz") == r["compressed"], "trace")
    return raw, uid, r["seconds"]


def audit(root, job, key):
    raw, uid, seconds = raw_case(root, job, key)
    return measure(raw, job, uid, seconds)


def validate_ticks(t, n, job):
    """Check individual deadlines, including passive phases between sync rows."""
    counts = t[:, 1:15]
    require(np.all(counts == np.floor(counts)) and np.all(counts >= 0)
            and np.all(t[:, 14] <= n) and np.all(t[:, 9] <= t[:, 8])
            and np.all(t[:, 17:] >= 0), "invalid counter or residual")
    start = 0
    for step, end in enumerate(np.flatnonzero(t[:, 1] == t[:, 2]), 1):
        block = t[start:end+1]
        bins = block[0, 3:7].astype(int)
        require(bins.sum() == n and np.all(block[:, 3:7] == bins), "bins changed mid-window")
        deepest = np.flatnonzero(bins)[-1]
        ticks = 1 if deepest == 0 else 2 << int(deepest)
        indices = np.arange(1, ticks+1)
        require(len(block) == ticks and np.all(block[:, 2] == block[0, 2])
                and block[0, 2] > 0 and np.all(block[:, 1]*ticks == indices*block[0, 2]),
                "missing or repeated half-step")
        rates = 1 << np.arange(4)
        due = (indices[:, None]*rates % ticks) == 0
        require(np.array_equal(due @ bins, block[:, 7]), "cell commits on wrong clock")
        if job["mode"] != "auto":
            expected = (step-1+indices/ticks)*(job["end"]/job["count"])
            require(np.array_equal(block[:, 0], expected), "physical clock mismatch")
        start = end+1
    require(start == len(t), "open interval")


def measure(raw, job, uid, seconds):
    rows = [line.split() for line in raw.splitlines()]
    n = job["n"]**3
    require(all(x[0] == b"TICK" and len(x) == 21 for x in rows[:-n]) and len(rows) > n
            and all(x[0] == b"CELL" and len(x) == 23 for x in rows[-n:]), "schema")
    ids = [row[1] for row in rows[-n:]]
    t = np.array([row[1:] for row in rows[:-n]], float)
    c = np.array([row[2:] for row in rows[-n:]], float)
    require(np.isfinite(t).all() and np.isfinite(c).all() and len(set(ids)) == n, "finite trace")
    validate_ticks(t, n, job)
    sync = t[:, 1] == t[:, 2]
    bins = t[sync, 3:7]
    mixed = (bins > 0).sum(axis=1) > 1
    v = c[:, 3]
    checks = dict(clock=bool(sync[-1] and t[-1, 0] == job["end"]
                            and np.all(np.diff(np.r_[0., t[:, 0]]) > 0)
                            and np.all(t[sync, 14] == 0) and np.all(t[:, 3:7].sum(axis=1) == n)),
                  positive=bool(t[:, 15:17].min() > 0 and v.min() > 0 and c[:, 4:6].min() > 0),
                  volume=bool(abs(v.sum()-1.) <= 1e-12),
                  budget=bool(t[:, 17].max() <= 1e-10),
                  projection=bool(t[:, 18].max() <= 1e-9),
                  gcl=bool(t[:, 19].max() <= 1e-12))
    starts = np.r_[0, np.where(sync)[0][:-1]+1]
    require(len(starts) == len(bins), "clock closures")
    expected = bins @ (1 << np.arange(4))
    posted = np.add.reduceat(t[:, 9], starts)
    checks["commits"] = bool(np.array_equal(expected, np.add.reduceat(t[:, 7], starts)))
    mode = job["mode"]
    if mode == "auto":
        checks["mixed"] = bool(mixed.sum() >= 2 and np.all(posted[mixed] > 0))
    elif mode == "equal":
        checks["equal"] = bool(np.all(bins[:, 0] == n) and len(bins) == job["count"])
    else:
        checks["mixed"] = bool(mixed.all() and np.all(posted > 0)
                               and len(bins) == job["count"] and t[:, 14].max() > 0)
        if mode == "deep":
            checks["depth"] = bool(np.all(bins > 0))
        else:
            checks["split"] = bool(np.all(bins[:, :2] == n//2))
    result = dict(workflow=uid, trace=sha(raw), seconds=seconds, ticks=len(t),
                  intervals=len(bins), mixed=int(mixed.sum()), bins=bins.astype(int).tolist(),
                  min_density=float(t[:, 15].min()), min_pressure=float(t[:, 16].min()),
                  max_budget=float(t[:, 17].max()), max_projection=float(t[:, 18].max()),
                  max_gcl=float(t[:, 19].max()), pending_max=int(t[:, 14].max()),
                  density_range=np.ptp(c[:, 4]).item(), volume_spread=float(n*np.ptp(v)),
                  work=dict(zip(("cells", "faces", "mixed_faces", "samples", "solves",
                                 "restaging", "projections"), t[:, 7:14].sum(axis=0).astype(int).tolist())),
                  div_rms=np.sqrt(v @ (c[:, 12:15]**2)).tolist(), checks=checks)
    if job["problem"] == "free":
        target = np.array([1., 1., 0., 0., 0., 0.125, -0.0625, 0.25])
        result["uniform_error"] = float(np.max(np.abs(c[:, 4:12]-target)))
        checks["stream"] = result["uniform_error"] < 1e-11 and result["volume_spread"] > 0
    if job["problem"] == "gas":
        checks["compression"] = result["density_range"] > 1e-3 and result["volume_spread"] > 1e-3
    return result, ids, c


def evaluate(phase, release_id, load_case):
    cases = {}
    tests = {}
    pairs = {}
    catalog = []

    def case(problem, mode, chart="rest", count=8, end=1/128):
        job = dict(**release_id, problem=problem, mode=mode, n=8, chart=chart,
                   end=end, count=count, threads=2)
        key = f"{problem}-{mode}-{chart}-{count}"
        record, ids, c = load_case(job, key)
        if not catalog:
            catalog.extend(ids)
        require(catalog == ids, "owner order")
        cases[key] = record
        tests[key] = all(record["checks"].values())
        return record, c

    for problem in ("free", "gas", "wave"):
        mixed, m = case(problem, "mixed")
        resumed, _ = case(problem, "resume")
        _, b = case(problem, "mixed", "boost")
        tests[problem+"-restart"] = mixed["trace"] == resumed["trace"]
        delta = np.abs(m[:, 4:12]-b[:, 4:12]).max(axis=0)
        pairs[problem+"-boost"] = delta.tolist()
        tests[problem+"-boost"] = bool(max(delta[:5]) <= 1e-8 and max(delta[5:]) <= 1e-9)
        if problem == "free":
            case(problem, "deep")
        else:
            _, e = case(problem, "equal")
            diff = float(np.abs(m[:, 4:12]-e[:, 4:12]).max())
            pairs[problem+"-equal"] = diff
            tests[problem+"-equal"] = diff <= 0.005
        if problem == "wave" and phase == "refine":
            _, ref = case(problem, "equal", count=128)
            errors = []
            for count in (8, 16, 32):
                data = m if count == 8 else case(problem, "mixed", count=count)[1]
                require(np.max(np.abs(data[:, :4]-ref[:, :4])) < 1e-12, "same physical cells")
                d = data[:, 4:12]-ref[:, 4:12]
                errors.append(ref[:, 3] @ np.column_stack((np.abs(d[:, :2]),
                              np.linalg.norm(d[:, 2:5], axis=1), np.linalg.norm(d[:, 5:], axis=1))))
            errors = np.array(errors)
            orders = np.log2(np.maximum(1e-30, errors[:-1])/np.maximum(1e-30, errors[1:]))
            tests["temporal"] = bool(np.all((orders >= 1.8) | (np.maximum(errors[:-1], errors[1:]) <= 1e-11))
                                     and max(errors[-1]) <= 0.005)
            pairs["temporal"] = dict(errors=errors.tolist(), orders=orders.tolist())
    case("cfl", "auto", count=1, end=1/16)
    return dict(**release_id, passed=all(tests.values()), tests=tests, pairs=pairs, cases=cases)


def main(root, phase):
    report=evaluate(phase, release(root), lambda job,key:audit(root,job,key))
    tests=report["tests"]
    pairs=report["pairs"]
    (root/(phase+".json")).write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    print("passed", sum(tests.values()), "/", len(tests), "failed", [k for k, v in tests.items() if not v])
    print(pairs)
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in ("short", "refine"):
        raise SystemExit("usage: review.py RESULTS short|refine")
    main(Path(sys.argv[1]), sys.argv[2])
