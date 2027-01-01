"""Replay both original decisions and any new measurements in this folder."""
import copy
import json
from pathlib import Path
import sys

import numpy as np

from decide import ROWS, compare, tables
from trace import digest

HERE = Path(__file__).resolve().parent


def rerun(side, box, history, coarse):
    # compare uses tuple keys for bin edges. Stored JSON represents them as lists.
    result = compare(side, box, np.loadtxt(history), coarse)
    return json.loads(json.dumps(result, allow_nan=False))


def main():
    old, fine = [tables.pair(side)[0] for side in (32, 64)]
    def path(n):
        return ROWS/f"magnetic-{n}-history.tsv"

    low = rerun(32, old, path(32), None)
    # Admission concerns the new trial only. Historical runs predate that decision.
    assert not low["passed"] and low["improvement"] == [False, False, True]
    original = rerun(64, fine, path(64), low)
    assert all(r["passed"] for r in original["internal"].values())
    misses = [i for i, r in enumerate(original["arepo"]) if not r["passed"]]
    assert misses == [0, 1, 7] and not original["passed"]
    assert [round(original["arepo"][i]["factor"], 2) for i in misses] == [1.72, 1.55, 2.04]
    print("original internal 6/6, AREPO 10/13", misses)
    verdict = dict(own32=low["internal"], own64=original["internal"], arepo64=original["arepo"])
    if sys.argv[1:2] == ["--original"]:
        Path(sys.argv[2]).write_text(json.dumps(verdict, indent=1, allow_nan=False) + "\n")
    if (HERE/"original.json").exists():
        assert verdict == json.loads((HERE/"original.json").read_text())
    perturbed = copy.deepcopy(fine)
    perturbed["bins"].reverse()
    assert rerun(64, perturbed, path(64), low)["arepo"] == original["arepo"]
    for change in ("missing", "duplicate", "count", "nonfinite"):
        bad = copy.deepcopy(fine)
        rows = bad["bins"]
        if change == "missing":
            rows.pop()
        if change == "duplicate":
            rows.append(rows[1])
        if change == "count":
            rows[1]["cells"] = 99
        if change == "nonfinite":
            rows[1]["field"][1] = float("nan")
        try:
            rerun(64, bad, path(64), low)
        except ValueError:
            continue
        raise AssertionError(change)
    print("misaligned, missing, duplicate, underpopulated and nonfinite controls passed")
    archived = json.loads((HERE/"baseline.json").read_text())
    partial = json.loads((HERE/"local-trace.json").read_text())
    assert len(archived) == 13 and len(partial["epochs"]) == 9
    assert not partial["complete"] and not partial["admission"]
    history = np.loadtxt(HERE/"history-32.tsv")
    assert history[-1, 0] == 0.44232 and history[-1, 1] == 567
    assert digest(HERE/"history-32.tsv") == "cd9f2fb810f9b44f627e4610db70794b9edfaee77a71e2760e8f84ff7f351289"
    assert "stronger than what its damping was tested with" in (HERE/"stop.txt").read_text()
    initial = json.loads((HERE/"initial.json").read_text())
    assert initial["sha256"] == [x["sha256"]["a-0.0156.bin"] for x in (archived[0], partial["epochs"][0])]
    assert sum(initial["gas"]["changed_values"]) == initial["gas"]["changed_values"][11] == 21
    assert max(initial["gas"]["max_relative"]) < 2e-16
    for a, b in zip(archived, partial["epochs"]):
        assert a["a"] == b["a"] and a["reference_a"] == b["reference_a"]
        for x, y in zip(a["bins"], b["bins"], strict=True):
            assert x.get("frozen") == y.get("frozen") and x.get("arepo") == y.get("arepo")
        np.testing.assert_allclose(b["mean"], [0, 0, 1], rtol=1e-12)
    assert next(e["a"] for e in archived if any(b.get("factor", 0) > 1.25 for b in e["bins"])) == 0.25
    refits = np.loadtxt(HERE/"refit.tsv")
    for a, k, count, median, _, residual, failed, missed in refits:
        row = next(e for e in archived if e["a"] == a)["bins"][int(k)]
        assert row["n"][0] == count and abs(row["native"] - median) < 1e-12
        assert residual < 7.5e-13 and failed == missed
    print("static replay rows and incomplete trial checked, no admission")
    coarse = None
    for side in (32, 64):
        saved = HERE/f"result-{side}.json"
        if saved.exists():
            result = json.loads(saved.read_text())
            history = HERE/f"history-{side}.tsv"
            assert side == 32 or coarse["passed"]
            current = rerun(side, result["field"], history, coarse)
            assert all(value == result[key] for key, value in current.items())
            print(side, current["passed"])
            coarse = current


if __name__ == "__main__":
    main()
