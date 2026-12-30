"""Audit the measured receiver tests and compare the active dark clock records."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
CASES = {"mixed1": "serial", "mixed4": "divided", "retry4": "guard"}
TESTS = {"reject_bad_drift_rows_together_and_retry", "empty_owner_rejects_an_unexpected_drift_return"}


def audit(rec):
    out = rec["progress"]
    lines = rec["receipt"].splitlines()
    digest = sha256(out.encode()).hexdigest()
    if (digest != rec["output_sha256"] or lines[-2:] != ["status 0", digest + "  progress"]
            or any(h + "  " + f not in lines for f, h in rec["inputs"].items())
            or rec["threads"] != 1):
        raise ValueError(f"invalid receipt for {rec['name']}")
    return out


def records(case, rec):
    n = int(case[-1])
    out = audit(rec)
    if (rec["args"] != ["timeout", "900", "python3", "-B", "case.py", case]
            or rec["cpu"] != n or rec["memory"] != "8Gi"
            or not out.rstrip().endswith("verified " + case)):
        raise ValueError(f"incomplete job or wrong parameters for {case}")
    # Other ranks can finish inside a long rank-zero JSON line. Verify
    # every completion first, then remove only those exact messages.
    marker = re.compile(rf"COMPLETE mode={CASES[case]} rank=(\d+) size={n} pid=(\d+)\n")
    done = marker.findall(out)
    if (sorted(int(i) for i, _ in done) != list(range(n))
            or len({pid for _, pid in done}) != n or out.count("COMPLETE ") != n):
        raise ValueError(f"incomplete rank set in {case}")
    lines = marker.sub("", out).splitlines()
    result = {}
    for kind, first in [("BOX", 0), ("BINS", 1), ("HOLE", 1)]:
        rows = [s for s in lines if s.startswith(kind + " ")]
        if [json.loads(s.split(" ", 1)[1])["step"] for s in rows] != list(range(first, 4)):
            raise ValueError(f"missing records for {case} {kind}")
        result[kind] = rows
    return result


def compare(baseline):
    data = json.loads((HERE / "drift.json").read_bytes())
    runs = data["workflows"]
    refs = json.loads(baseline.read_bytes())
    if (set(runs) != TESTS | set(CASES) or set(refs) != set(CASES)
            or len({runs[k]["inputs"]["solver"] for k in CASES}) != 1):
        raise ValueError("unexpected workflow set or mixed MPI executables")
    for test in TESTS:
        rec = runs[test]
        out = audit(rec)
        name = "cosmic::block_clock::tests::" + test
        if (rec["args"] != ["timeout", "420", "./solver", "--exact", name, "--nocapture"]
                or rec["cpu"] != 1 or rec["memory"] != "3Gi"
                or f"test {name} ... ok" not in out
                or "test result: ok. 1 passed; 0 failed" not in out):
            raise ValueError(f"missing receiver test {test}")
    for case in CASES:
        ref, run = refs[case], runs[case]
        if (ref["source"] != data["source"]["base"]
                or ref["output_sha256"] != data["baseline_outputs"][case]
                or any(ref["inputs"][k] != run["inputs"][k] for k in ["mpi.tar", "case.py"])
                or records(case, ref) != records(case, run)):
            raise ValueError(f"changed reference or active records for {case}")
    print("Two receiver tests passed. All 30 mixed clock records match the earlier runs.")


if __name__ == "__main__":
    default = HERE.parent / "active-k08-clocks" / "repeat.json"
    compare(Path(sys.argv[1]) if len(sys.argv) > 1 else default)
