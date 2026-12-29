#!/usr/bin/env python3
"""Replay the three-dimensional magnetic refinement and separate time-step errors."""
import contextlib
import io
import json
import re
import sys

import controls
from check import BUDGET, CASES, DYNAMIC, ROOT, bounds, read, require, verify

GRIDS = (24, 48, 72, 96, 144)
FINE = [(case, n) for case in DYNAMIC for n in GRIDS[2:]] + [(case+"-half", 96) for case in DYNAMIC]


def load(root):
    base, fine = root / "integrated", root / "refinement"
    repeat, reference = root / "induction", root / "reference"
    verify(root)
    verify(base, source="be1451ec")
    verify(fine, source="1a5f3bd0", cases=FINE)
    verify(repeat, source="22cb6fc6")
    verify(reference, source="2ba5de8c")
    for folder in (base, fine, repeat, reference):
        with contextlib.redirect_stdout(io.StringIO()):
            controls.report(folder / "controls")
    physical = json.loads((reference / "states.json").read_text())
    prior = json.loads((repeat / "states.json").read_text())
    require(set(physical) == set(prior) == {f"{c}{n}" for c, n in CASES}, "missing or extra endpoint")
    records = [json.loads((folder / "manifest.json").read_text())["records"]
               for folder in (root, base, repeat, reference)]
    result = {}
    count = 0
    for case, n in CASES:
        path = f"cases/{case}{n}.txt"
        data = read(root / path, case, n)
        require(all(data == read(copy / path, case, n) for copy in (base, repeat, reference)),
                f"old measurements changed in {path}")
        item = physical[f"{case}{n}"]
        earlier = prior[f"{case}{n}"]
        require(item["checkpoints"] == [m[path]["checkpoint_sha256"] for m in records]
                and earlier["checkpoints"] == item["checkpoints"][:3]
                and earlier["physical_state_sha256"] == item["physical_state_sha256"]
                and re.fullmatch("[0-9a-f]{64}", item["physical_state_sha256"]),
                f"unmatched checkpoint for {path}")
        count += len(data)
        if case in DYNAMIC:
            result[case, n] = data
    print(f"All {count} samples in the original {len(CASES)} runs repeat exactly.")
    for case, n in FINE:
        result[case, n] = read(fine / "cases" / f"{case}{n}.txt", case, n)
    return result


def compare(data):
    require(set(data) == set(FINE) | {(case, n) for case in DYNAMIC for n in GRIDS[:2]},
            "missing or extra comparison")
    checks = {}
    print()
    print("| Case | Grid | RMS height | Mean pressure | Transverse energy | Heat removed |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    for mode in DYNAMIC:
        for case, n in [(mode, n) for n in GRIDS] + [(mode+"-half", 96)]:
            group = data[case, n]
            r = group[-1]
            print(f"| {case} | {n//3}² × {n} | {r['height']:.7g} | {r['pressure']:.7g} | "
                  f"{r['transverse']:.6g} | {r['heat']:.5g} |")
            checks[f"{case}{n} diagnostics"] = (
                bounds(group) and r["transverse"] > 1e-10
                and max(abs(x["gravity_balance"]) for x in group) < 1e-7)
            if mode == "cooled":
                matched = data[case.replace("cooled", "adiabatic"), n][-1]
                checks[f"{case}{n} cooling"] = (r["heat"] > 0 and matched["heat"] == 0
                                               and r["pressure"] < matched["pressure"])
            if case != mode:
                first, second = data[mode, n][0], group[0]
                require(first == second, "different initial condition in time check")
    print()
    print("| Case | Energy 48 to 72 | Energy 96 to 144 | Half-step energy | Half-step pressure | Half-step height |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    for mode in DYNAMIC:
        def change(n, m, key, time=False):
            a = data[mode, n][-1][key]
            b = data[mode + ("-half" if time else ""), m][-1][key]
            require(b > 0 and a >= 0, "nonpositive reference")
            return abs(a-b)/b

        first = change(48, 72, "transverse")
        last = change(96, 144, "transverse")
        checks[f"{mode} magnetic refinement"] = last < min(.05, first)
        fields = ("pressure", "height")
        for a, b in zip(GRIDS, GRIDS[1:]):
            checks[f"{mode} gas {a} to {b}"] = all(change(a, b, field) < .05 for field in fields)
        temporal = [change(96, 96, key, time=True) for key in ("transverse", *fields)]
        checks[f"{mode} time"] = max(temporal) < .01
        print(f"| {mode} | {first:.4%} | {last:.4%} | " + " | ".join(f"{100*e:.3g}%" for e in temporal) + " |")
    print()
    for name, keys in [("Conserved residual", BUDGET), ("Energy residual", ["total"]),
                       ("Vertical flux error", ["flux"]), ("Centred h div B", ["centred"]),
                       ("Peak face h div B", ["face"]), ("Relative RMS face error", ["face_rms"]),
                       ("Gravity work identity", ["gravity_balance"])]:
        peak = max(abs(row[k]) for group in data.values() for row in group for k in keys)
        print(f"{name} {peak:.4g}")
    failed = [key for key, passed in checks.items() if not passed]
    print("Failed " + ", ".join(failed) if failed else "All short three-dimensional refinement checks pass.")
    return not failed


if __name__ == "__main__":
    try:
        sys.exit(0 if compare(load(ROOT)) else 1)
    except (ValueError, KeyError, OSError, IndexError, OverflowError, ZeroDivisionError) as err:
        print(f"Invalid evidence: {err}", file=sys.stderr)
        sys.exit(2)
