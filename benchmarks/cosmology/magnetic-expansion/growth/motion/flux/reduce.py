"""Verify the stored growth decisions and reduce warm transverse guide endpoints."""
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

import material

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import motion as m
from motion import require


def digest(b):
    return sha256(b).hexdigest()


def preflight():
    meta = json.loads((HERE/"controls.json").read_bytes(), object_pairs_hook=m.j.unique)
    sources = {p: (HERE/p).read_bytes() for p in ("material.py", "test_material.py")}
    names = re.findall(r"def test_(\w+)\(", sources["test_material.py"].decode())
    require(len(names) == 5 and set(names) == set(meta["runs"]), "test inventory")
    for k, item in meta["runs"].items():
        name = "om26-c2flux30"+meta["revision"][:8]+"-"+k.replace("_", "-")+".1"
        text = item["progress"]
        hashes = {p: digest(b) for p, b in sources.items()}
        sha = digest(text.encode())
        receipt = item["receipt"].splitlines()
        require(item["name"] == name and item["threads"] == item["cpu"] == 1
                and item["memory"] == "1Gi" and item["inputs"] == hashes
                and all(v+"  "+p in receipt for p, v in hashes.items())
                and item["args"] == ["python3", "-B", "test_material.py", "Flux.test_"+k, "-v"]
                and item["output_sha256"] == sha and receipt[-2:] == ["status 0", sha+"  progress"]
                and "Ran 1 test" in text and text.rstrip().endswith("OK"), k)
    return len(names)


def layers(lines, row, n, step, a):
    pts = m.values(iter([lines[row-1]]), "PLANES", step, 3*n)
    _, widths, _ = m.planes(pts, n)
    stream = iter(lines[row+1:row+1+n**3])
    cells = [m.j.read(stream, "GAS", i) for i in range(n**3)]
    base = m.GUIDE*math.sqrt(a)
    h = [w[0] for w in widths[:n]]
    mass, flux = [], []
    scatter = transverse = 0.
    for i, dx in enumerate(h):
        slab = cells[i::n]
        vol = math.fsum(c["volume"] for c in slab)
        require(abs(vol/dx-1) <= 1.e-12, "transverse area")
        mass.append(math.fsum(c["m"] for c in slab))
        flux.append(math.fsum(c["By"]*c["volume"] for c in slab)/base)
        for c in slab:
            scatter = max(scatter, abs(c["m"]/c["volume"]-mass[i]/vol)/m.GAS,
                          abs(c["By"]/base-flux[i]/vol))
            transverse = max(transverse, math.hypot(c["Bx"], c["Bz"])/base,
                             math.hypot(c["jy"], c["jz"])/c["m"])
    data = material.compare(h, mass, flux)
    symmetry = max(abs(x-y) for v in (h, mass, flux) for x, y in zip(v, reversed(v)))/min(h)
    data.update(mass_error=abs(math.fsum(mass)/m.GAS-1), reflection=symmetry,
                scatter=scatter, transverse=transverse)
    return data


def diagnostics(raw, n, steps):
    lines = raw.decode("ascii").splitlines()
    q = [i for i, line in enumerate(lines) if line.startswith("CELLS ")]
    bias = []
    for line in lines:
        if line.startswith("PLANES "):
            pts = m.values(iter([line]), "PLANES", len(bias), 3*n)
            bias.append(abs((pts[0]+pts[n-1]-1)*.5))
    require(len(bias) == steps+1 and len(q) == 2, "geometry history")
    start = layers(lines, q[0], n, 0, m.START)
    end = layers(lines, q[1], n, steps, m.g.END)
    initial = max(abs(s-material.cumulative(i/n)) for i, s in enumerate(start["mass_fraction"]))
    initial = max(initial, max(abs(b-1) for b in start["measured"]), start["peak"])
    checks = ("imbalance", "mass_error", "reflection", "scatter", "transverse", "inverse_peak")
    largest = max(initial, max(bias), *(abs(row[k]) for k in checks for row in (start, end)))
    return dict(initial=initial, anchor=max(bias), consistency=largest, valid=largest <= 1.e-10,
                start={k: start[k] for k in checks}, end=end)


def report(profile):
    root = HERE.parent if profile == "linear" else HERE.parent/profile
    archive = json.loads((root/"rows/provenance.json").read_bytes(), object_pairs_hook=m.j.unique)
    require(archive.get("profile", "linear") == profile and
            archive["through"] == ("n16" if profile in ("product", "half") else "n8"), "study identity")
    measured = m.summary(m.review(root/"rows"))
    report = json.dumps(measured, sort_keys=True, indent=2, allow_nan=False)+"\n"
    require(report.encode() == (root/"results.json").read_bytes(), "growth comparison")
    cases = {}
    for key, case in m.inventory(archive["through"], profile).items():
        grid, name, n, steps = case
        if name != "warm-guide":
            continue
        raw = m.authenticate(root/"rows", key, archive["runs"][key], archive["solver"], case)
        cases[key] = diagnostics(raw, n, steps)
    return dict(growth_passed=measured["passed"], cases=cases)


if __name__ == "__main__":
    n = preflight()
    data = {k: report(k) for k in ("linear", "compact", "product")}
    print(json.dumps(dict(controls=n, profiles=data), sort_keys=True, indent=2, allow_nan=False))
