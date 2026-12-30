"""The instability of the magnetic force.

python3 shock/report.py --shock      errors behind the shock at the end
python3 shock/report.py --rest       gas at rest in a field without a force
python3 shock/report.py --galaxies   the most that a disturbance can have grown in the galaxies"""

import math
import sys
from pathlib import Path

HERE = Path(__file__).parent


def runs(name):
    found = {}
    for line in (HERE / f"{name}.txt").read_text().splitlines():
        if line.startswith("RUN "):
            rows = found[line[4:]] = []
        else:
            rows.append(line.split())
    return found


def shock():
    print("| Case | Cells along x | Gas pressure, force alone | with heat | Motion across, force alone | with heat |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    found = runs("shock")
    names = {"none": "no field", "weak2": "a quarter of the field", "weak4": "half of the field", "base": "full field", "step": "half of the time step", "regular": "nearly regular first mesh", "wide": "box twice as long", "side": "box twice as thick"}
    for key, label in names.items():
        for cells in ("96", "192", "288", "384", "768"):
            pair = [found.get(f"{key}-{cells}-{heat}") for heat in (0, 1)]
            if pair == [None, None]:
                continue
            ends = [next((r for r in p or [] if r[:3] == ["PLATEAU", "time", "0.6"]), None) for p in pair]
            pick = lambda word, form: [form(float(e[e.index(word) + 1])) if e else "not finished" for e in ends]
            press = pick("pressure", lambda x: f"{100 * x:+.1f}%")
            across = pick("across_v", lambda x: f"{x:.3f}")
            print(f"| {label} | {cells} | " + " | ".join(press + across) + " |")


def rest():
    print("| Case | Magnetic / gas pressure | Fastest growth by e takes (crossings) | Speed at the end | Energy from nowhere, force alone | Energy of the gas, with heat |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    found = runs("rest")
    names = {"r010": ("", 0.01), "r030": ("", 0.03), "r060": ("", 0.06), "r100": ("", 0.1), "r200": ("", 0.2), "r500": ("", 0.5), "noforce": ("no force", 0.5), "step": ("a third of the time step", 0.5), "fine": ("24³ cells", 0.5), "regular": ("nearly regular first mesh", 0.5), "fixed": ("mesh at rest", 0.5), "fixed060": ("mesh at rest", 0.06)}
    for key, (label, ratio) in names.items():
        rows = [r for r in found[f"{key}-0"] if r[0] == "REST"]
        at = [(float(r[2]), float(r[6])) for r in rows]
        # Over 20 crossings, after the first 20, in which the errors of the first fits set in.
        slopes = [
            math.log(b[1] / a[1]) / (b[0] - a[0])
            for a in at
            for b in at
            if a[0] >= 20 and b[0] - a[0] == 20 and a[1] > 1e-9
        ]
        most = max(slopes, default=0)
        growth = f"{1 / most:.0f}" if most > 0.003 else "none"
        if at[-1][0] < 40:
            growth = "stopped early"
        ends = [[r for r in found[f"{key}-{heat}"] if r[0] == "REST"][-1] for heat in (0, 1)]
        heat = "" if key == "noforce" else f"{100 * float(ends[1][-1]):+.2f}%"
        print(f"| {label or '16³ cells'} | {ratio} | {growth} | {float(ends[0][6]):.4f} | {100 * float(ends[0][-1]):+.2f}% | {heat} |")


def galaxies():
    print("| Run | Mean ratio by energy | Largest ratio | Crossings there | Largest growth |")
    print("| --- | ---: | ---: | ---: | ---: |")
    name = None
    for line in (HERE / "galaxies.txt").read_text().splitlines():
        word = line.split()
        if word[0] == "UNSTABLE":
            name, mean, top = word[1], word[6], None
        elif line.startswith("  most ratio") and top is None:
            top = word
        elif line.startswith("  most growth") and name:
            kind = "with heat" if name.startswith("warmed") else "force alone"
            most = math.expm1(float(word[-1]))
            print(f"| {name.split('/')[1]} pc, {kind} | {float(mean):.5f} | {float(top[3]):.3f} | {top[5]} | {100 * most:.1f}% |")
            name = None


if __name__ == "__main__":
    {"--shock": shock, "--rest": rest, "--galaxies": galaxies}[sys.argv[1]]()
