#!/usr/bin/env python3
"""Tabulate finished periods of the C02 matrix from the logs of moving-wave-ladder.

usage: summary.py DIRECTORY   (logs named WAVE-MESH-MOTION-N.log)
"""

import math
import re
import sys
from pathlib import Path

NAME = re.compile(r"(standing|travelling)-(regular|jitter)-(fixed|rigid|sampled)-(\d+)\.log")


def read(path):
    """Last state and the extremes of the budgets of one case."""
    case = {"done": 0, "gcl": 0.0, "solve": 0.0, "density": math.inf, "pressure": math.inf}
    for line in path.read_text().splitlines():
        word = line.split()
        if not word:
            continue
        if word[0] == "LADDER":
            case["macros"] = int(word[6])
        elif word[0] == "STATE":
            case["done"], case["time"] = int(word[1]), float(word[2])
            case["error"], case["gain"] = float(word[4]), float(word[5])
        elif word[0] == "MACRO":
            values = [float(w) for w in word[8:12]]
            case["gcl"] = max(case["gcl"], values[0])
            case["solve"] = max(case["solve"], values[1])
            case["density"] = min(case["density"], values[2])
            case["pressure"] = min(case["pressure"], values[3])
    return case


def main():
    cases = {}
    for path in sorted(Path(sys.argv[1]).glob("*.log")):
        if match := NAME.fullmatch(path.name):
            case = read(path)
            if "error" in case:
                cases[(*match.groups()[:3], int(match[4]))] = case
    sizes = sorted({key[3] for key in cases})
    families = sorted({key[:3] for key in cases}, key=lambda f: (f[0], f[1] != "regular", f[2]))
    head = [f"{n}³" for n in sizes] + [f"{a}³→{b}³" for a, b in zip(sizes, sizes[1:])]
    print("| Wave | Sites | Motion | " + " | ".join(head) + " |")
    print("| --- | --- | --- |" + " ---: |" * len(head))
    finished = []
    for family in families:
        errors, cells = {}, []
        for n in sizes:
            case = cases.get((*family, n))
            if case is None:
                cells.append("–")
            elif case["done"] < case.get("macros", 2 * n):
                cells.append(f"{case['done']}/{case['macros']}")
            else:
                errors[n] = case["error"]
                finished.append(case)
                cells.append(f"{100 * case['error']:.2f}%")
        for a, b in zip(sizes, sizes[1:]):
            both = a in errors and b in errors
            order = math.log(errors[a] / errors[b], b / a) if both else None
            cells.append(f"{order:.2f}" if both else "–")
        print("| " + " | ".join([*family, *cells]) + " |")
    if finished:
        print(
            f"\n{len(finished)} finished periods: largest volume defect "
            f"{max(c['gcl'] for c in finished):.1e}, largest solver residual "
            f"{max(c['solve'] for c in finished):.1e}, smallest density "
            f"{min(c['density'] for c in finished):.4f}, smallest pressure "
            f"{min(c['pressure'] for c in finished):.5f}."
        )


if __name__ == "__main__":
    main()
