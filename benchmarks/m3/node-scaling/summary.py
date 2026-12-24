#!/usr/bin/env python3
"""Tables of PROTOCOL.md from logs pmSIDE-nNODES and mhd-MOTION-nNODES.

usage: summary.py DIRECTORY
"""

import re
import sys
from pathlib import Path

FIELD = re.compile(r"(\w+)=(\[[^]]*\]|\S+)")
PARTS = ("solve", "clip", "cell messages", "operators", "row messages", "sweeps", "ledger", "update")
WEAK = ((128, 1, 256, 8), (256, 1, 512, 8))


def particles(path):
    """Phases are summed from the start in the log, so take differences."""
    rows, end = [], False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(("START ", "STEP ")):
            rows.append(dict(FIELD.findall(line)))
        end = end or line.startswith("END ")
    if not end or len(rows) != 4:
        return None
    wall = [float(r["wall_s"]) for r in rows[1:]]
    mean = {k: (float(rows[3][k].split("/")[1]) - float(rows[1][k].split("/")[1])) / 2
            for k in ("decompose_s", "build_s", "walk_s", "wait_s", "mesh_s")}
    pairs = [sum(map(int, r["pairs"].strip("[]").split(","))) for r in rows[2:]]
    return {"first": wall[0], "step": sum(wall[1:]) / 2, "pairs": sum(pairs) / 2,
            "peak": float(rows[3]["peak_mib"].split("/")[0]), **mean}


def waves(path):
    parts, wall, start = {}, None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        word = line.split()
        if line.startswith("MACRO 1 "):
            wall = max(wall or 0.0, float(word[7]))
        elif line.startswith("START 0 "):
            start = max(start or 0.0, float(word[2]))
        elif line.startswith("TIME 0 "):
            parts[" ".join(word[4:])] = float(word[2])
    return wall and {"step": wall, "start": start, "parts": parts}


def load(place, pattern, read):
    found = {}
    for path in sorted(place.glob("*.log")):
        if match := re.fullmatch(pattern, path.stem):
            case, mark = read(path), path.with_suffix(".hash")
            if case and mark.exists():
                case["hash"] = mark.read_text(encoding="utf-8").split()[-1]
                found.setdefault(match[1], {})[int(match[2])] = case
    return found


def speed(cases, nodes):
    first = min(cases)
    gain = cases[first]["step"] / cases[nodes]["step"]
    return f"{gain:.2f}× | {gain * first / nodes:.0%}"


def main():
    place = Path(sys.argv[1])
    boxes = load(place, r"pm(\d+)-n(\d+)", particles)
    mhd = load(place, r"mhd-(\w+)-n(\d+)", waves)
    good = True
    print("| Particles | Nodes | First step | Later steps | Speed | Efficiency | Waiting | Peak per rank |")
    print("| --- |" + " ---: |" * 7)
    for side in sorted(boxes, key=int):
        for n, c in sorted(boxes[side].items()):
            print(f"| {side}³ | {n} | {c['first']:.1f} s | {c['step']:.1f} s | {speed(boxes[side], n)} "
                  f"| {c['wait_s'] / c['step']:.0%} | {c['peak']:.0f} MiB |")
    print("\n| Particles | Nodes | Domains | Trees | Walk | Wait | Mesh |")
    print("| --- |" + " ---: |" * 6)
    for side in sorted(boxes, key=int):
        for n, c in sorted(boxes[side].items()):
            phase = " | ".join(f"{c[k]:.2f}" for k in ("decompose_s", "build_s", "walk_s", "wait_s", "mesh_s"))
            print(f"| {side}³ | {n} | {phase} |")
    print("\n| Pair | Time of one step | Efficiency | Pairs per particle and step | Efficiency per pair |")
    print("| --- |" + " ---: |" * 4)
    for small, a, large, b in WEAK:
        x, y = boxes.get(str(small), {}).get(a), boxes.get(str(large), {}).get(b)
        if x and y:
            work = [x["pairs"] / small**3, y["pairs"] / large**3]
            ratio = x["step"] / y["step"]
            print(f"| {small}³ on {a}, {large}³ on {b} | {x['step']:.1f} s, {y['step']:.1f} s | {ratio:.0%} "
                  f"| {work[0]:.0f}, {work[1]:.0f} | {ratio * work[1] / work[0]:.0%} |")
    print("\n| Cells | Nodes | Initial solve | One interval | Speed | Efficiency |")
    print("| --- |" + " ---: |" * 5)
    for motion in sorted(mhd):
        for n, c in sorted(mhd[motion].items()):
            print(f"| {motion} | {n} | {c['start']:.0f} s | {c['step']:.0f} s | {speed(mhd[motion], n)} |")
    print("\n| Cells | Nodes | " + " | ".join(p.capitalize() for p in PARTS) + " |")
    print("| --- |" + " ---: |" * (len(PARTS) + 1))
    for motion in sorted(mhd):
        for n, c in sorted(mhd[motion].items()):
            print(f"| {motion} | {n} | " + " | ".join(f"{c['parts'].get(p, 0):.0f}" for p in PARTS) + " |")
    print()
    for name, cases in [*((f"{s}³", boxes[s]) for s in sorted(boxes, key=int)), *sorted(mhd.items())]:
        same = len({c["hash"] for c in cases.values()}) == 1
        good &= same
        print(f"CHECK {name}: {'same' if same else 'DIFFERENT'} final state on {', '.join(map(str, sorted(cases)))} nodes")
    return good


if __name__ == "__main__":
    sys.exit(not main())
