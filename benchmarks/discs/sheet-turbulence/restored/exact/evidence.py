"""Prepare inputs or verify archived outputs, with no simulation or job submission.

Usage: python3 evidence.py prepare ORIGINAL_RUNS CASE WORK
       python3 evidence.py audit ORIGINAL_RUNS CASE WORK

In audit mode WORK contains the native.py stdout as progress and run/
with the final checkpoint and history. ORIGINAL_RUNS contains one directory
per case, with the original unsliced reference history and periodic checkpoint.
"""
import json
from pathlib import Path
import struct
import sys

import five
from native import archive, HOLDOUT, LAST, inspect
from probe import digest, require, LIBM, ORIGINAL


def reference(folder, case):
    state = (folder / case / "restart.bin").read_bytes()
    table = (folder / case / "history.tsv").read_bytes()
    require(digest(state) == archive()["runs/" + case + "/restart.bin"]
            and digest(table) == five.CASES[case], "original SHA-256")
    time, = struct.unpack_from("<d", state, 112 + 18 * 8)
    prefix = b"".join(table.splitlines(keepends=True)[:2 + int(4 * time)])
    check = inspect(case, state, prefix)
    old = five.read(table, five.BASE)
    require(check["rows"] + HOLDOUT[case] == len(old) and float(old[-1]["t"]) == LAST[case]
            and not five.summary(old)["violations"], "reference history")
    return state, table, prefix, check


def prepare(folder, case, work):
    state, table, prefix, check = reference(folder, case)
    work.mkdir(parents=True, exist_ok=False)
    (work / "saved").write_bytes(state)
    (work / "rows").write_bytes(prefix)
    parent = dict(case=case, stage="archive", rc=0, after=check, solver=ORIGINAL,
                  math=LIBM, reference=digest(table), holdout=HOLDOUT[case])
    (work / "parent").write_text(json.dumps(parent, indent=2, sort_keys=True) + "\n")
    return parent


def audit(folder, case, work):
    _, table, prefix, check = reference(folder, case)
    result = json.loads((work / "progress").read_bytes())
    raw = (work / "run/restart.bin").read_bytes()
    body = (work / "run/history.tsv").read_bytes()
    end = inspect(case, raw, body)
    require(result["rc"] == 0 and result["case"] == case and result["stage"] == "tail"
            and result["solver"] == ORIGINAL and result["math"] == LIBM
            and result["before"] == check and result["after"] == end
            and result["log"].startswith("COMPLETE ") and end["time"] == LAST[case],
            "replay identity")
    old, new = (five.read(b, five.BASE) for b in (table, body))
    report = five.compare(old, new)
    require(body.startswith(prefix) and len(old) == len(new)
            and report["status"] == "covered" and report["exact_science_on_overlap"]
            and report["budget_exact_on_overlap"], "physical or replay mismatch")
    original, regenerated = (b[len(prefix):].splitlines() for b in (table, body))
    require(len(original) == len(regenerated) == HOLDOUT[case] and
            all(a.rsplit(b"\t", 1)[0] == b.rsplit(b"\t", 1)[0] for a, b in zip(original, regenerated)),
            "changed non-wall column")
    report.update(inherited=check["rows"], replayed=len(regenerated), checkpoint=end)
    return report


if __name__ == "__main__":
    action, path, key, destination = sys.argv[1:]
    require(key in five.CASES, "unknown case")
    operation = {"prepare": prepare, "audit": audit}[action]
    print(json.dumps(operation(Path(path), key, Path(destination)), indent=2, sort_keys=True))
