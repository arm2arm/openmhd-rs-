#!/usr/bin/env python3
"""Apply PROTOCOL.md to the logs of the flow-following waves.

usage: summary.py DIRECTORY   (NAME.PART.log with NAME = WAVE-flow|control|half-N)

Divergence has its own rows: verdict.py --flow in ../paired-divergence.
"""

import math
import re
import sys
from pathlib import Path

NAME = re.compile(r"(strong|strong-standing)-(flow|control|half)-(\d+)\.(\d+)\.log")
SIZES = (8, 16, 32)
USED = ("LADDER", "STATE", "GAS", "FACES", "FLOW", "MACRO", "BUDGET", "MEAN")


def read(paths):
    """States, budgets and face changes of one case from all its parts."""
    case = {"states": {}, "gas": {}, "faces": {}, "path": 0.0, "macros": None}
    worst = dict.fromkeys(("gcl", "solve", "budget", "mean"), 0.0)
    least = {"density": math.inf, "pressure": math.inf}
    for path in paths:
        for line in path.read_text().splitlines():
            word = line.split()
            if not word or word[0] not in USED:
                continue
            value = [float(w) for w in word[2:]] if word[0] != "LADDER" else []
            if word[0] == "LADDER":
                case["macros"] = int(word[6])
            elif word[0] == "STATE":
                case["states"][int(word[1])] = value[2]
            elif word[0] == "GAS":
                case["gas"][int(word[1])] = value
            elif word[0] == "FACES":
                case["faces"][int(word[1])] = value
            elif word[0] == "FLOW":
                case["path"] = max(case["path"], value[0])
            elif word[0] == "MACRO":
                worst["gcl"] = max(worst["gcl"], value[6])
                worst["solve"] = max(worst["solve"], value[7])
                least["density"] = min(least["density"], value[8])
                least["pressure"] = min(least["pressure"], value[9])
            elif word[0] in ("BUDGET", "MEAN"):
                worst[word[0].lower()] = max(worst[word[0].lower()], value[0])
    done = max(case["states"], default=0)
    case.update(worst, **least, done=done, finished=done == case["macros"])
    if case["finished"]:
        case["error"] = [case["states"][done], *case["gas"][done]]
        case["born"], case["died"] = (
            sum(int(f[k]) for f in case["faces"].values()) for k in (0, 1)
        )
    return case


def slope(errors):
    """Least-squares order over SIZES."""
    x = [-math.log(n) for n in SIZES]
    y = [math.log(e) for e in errors]
    a, b = sum(x) / len(x), sum(y) / len(y)
    return sum((u - a) * (v - b) for u, v in zip(x, y)) / sum((u - a) ** 2 for u in x)


def main():
    parts = {}
    for path in Path(sys.argv[1]).glob("*.log"):
        if match := NAME.fullmatch(path.name):
            key = (match[1], match[2], int(match[3]))
            parts.setdefault(key, []).append((int(match[4]), path))
    cases = {key: read([p for _, p in sorted(found)]) for key, found in parts.items()}
    print("| Wave | Sites | N | B | Velocity | Density | Pressure | Born | Died | Longest path |")
    print("| --- | --- | ---: |" + " ---: |" * 7)
    for key in sorted(cases):
        case = cases[key]
        if not case["finished"]:
            print(f"| {key[0]} | {key[1]} | {key[2]} | {case['done']}/{case['macros']} |")
            continue
        errors = " | ".join(f"{100 * e:.3f}%" for e in case["error"])
        print(
            f"| {key[0]} | {key[1]} | {key[2]} | {errors} | {case['born']} | {case['died']}"
            f" | {case['path']:.3f} |"
        )
    failed = 0
    for wave in ("strong", "strong-standing"):
        found = [cases.get((wave, "flow", n)) for n in SIZES]
        half = cases.get((wave, "half", 16))
        if not all(c and c["finished"] for c in (*found, half)):
            print(f"\nNO VERDICT {wave}")
            continue
        checks = {}
        for k, name in enumerate(("field", "velocity")):
            errors = [c["error"][k] for c in found]
            order = slope(errors)
            print(f"\n{wave} {name}: order {order:.3f}, finest {errors[-1]:.3%}", end="")
            checks[f"{name} order"] = order >= 1.8
            checks[f"{name} size"] = errors[-1] <= 0.02
        for k, name in ((2, "density"), (3, "pressure")):
            errors = [c["error"][k] for c in found]
            checks[f"{name} falls"] = errors[0] > errors[1] > errors[2]
        change = abs(half["error"][0] / found[1]["error"][0] - 1)
        print(f"\n{wave} half intervals at 16³ change the field error by {change:.2%}")
        checks["steps"] = change <= 0.10
        for c, n in zip((*found, half), (*SIZES, 16)):
            for name, limit in (("budget", 1e-10), ("gcl", 1e-12), ("solve", 1e-9), ("mean", 1e-10)):
                checks[f"{name} {n}"] = c[name] <= limit
            checks[f"positive {n}"] = min(c["density"], c["pressure"]) > 0
            checks[f"births {n}"] = c["born"] >= n**3
        wrong = [name for name, good in checks.items() if not good]
        failed += bool(wrong)
        print(f"VERDICT {wave} " + ("FAIL " + ", ".join(wrong) if wrong else "pass"))
    return failed


if __name__ == "__main__":
    sys.exit(bool(main()))
