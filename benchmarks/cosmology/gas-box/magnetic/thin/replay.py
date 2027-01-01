"""Replay both original decisions and any new measurements in this folder."""
import copy
import json
from pathlib import Path

import numpy as np

from decide import ROWS, bins, compare, tables

HERE = Path(__file__).resolve().parent


def rerun(side, box, history, coarse):
    return compare(side, box, np.loadtxt(history), coarse)


def main():
    old, fine = [tables.pair(side)[0] for side in (32, 64)]
    path = lambda n: ROWS/f"magnetic-{n}-history.tsv"
    low = rerun(32, old, path(32), None)
    # Admission concerns the new trial only. Historical runs predate that decision.
    assert not low["passed"] and low["improvement"] == [False, False, True]
    original = rerun(64, fine, path(64), dict(low, passed=True))
    assert all(r["passed"] for r in original["internal"].values())
    misses = [i for i, r in enumerate(original["arepo"]) if not r["passed"]]
    assert misses == [0, 1, 7] and not original["passed"]
    assert [round(original["arepo"][i]["factor"], 2) for i in misses] == [1.72, 1.55, 2.04]
    print("original internal 6/6, AREPO 10/13", misses)
    perturbed = copy.deepcopy(fine)
    perturbed["bins"].reverse()
    assert rerun(64, perturbed, path(64), dict(low, passed=True))["arepo"] == original["arepo"]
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
            rerun(64, bad, path(64), dict(low, passed=True))
        except ValueError:
            continue
        raise AssertionError(change)
    print("misaligned, missing, duplicate, underpopulated and nonfinite controls passed")
    coarse = None
    for side in (32, 64):
        saved = HERE/f"result-{side}.json"
        if saved.exists():
            result = json.loads(saved.read_text())
            history = HERE/f"history-{side}.tsv"
            current = rerun(side, result["field"], history, coarse)
            assert all(value == result[key] for key, value in current.items())
            print(side, current["passed"])
            coarse = current


if __name__ == "__main__":
    main()
