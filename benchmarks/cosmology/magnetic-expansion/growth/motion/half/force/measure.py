"""Independently recover the softening change from the opening catalogue."""
from hashlib import sha256
from itertools import product
import json
import lzma
from math import fsum, sqrt
from pathlib import Path
import re
import sys

import opening as f

HERE = Path(__file__).resolve().parent
MOTION = HERE.parents[1]
sys.path.insert(0, str(MOTION.parents[1]/"joint"))
sys.path.insert(0, str(MOTION.parents[2]/"coupled-box"))
import joint as j
from joint import require
import softening


def controls(record="controls.json", files=("opening.py", "test_opening.py"),
             suite="Opening", count=5):
    runs = json.loads((HERE/record).read_bytes(), object_pairs_hook=j.unique)["runs"]
    hashes = {p: sha256((HERE/p).read_bytes()).hexdigest() for p in files}
    tests = re.findall(r"def test_(\w+)\(", (HERE/files[-1]).read_text())
    require(len(tests) == count and set(runs) == set(tests), "control coverage")
    for test, data in runs.items():
        out = data["progress"]
        sha = sha256(out.encode()).hexdigest()
        require(data["args"] == ["python3", "-B", files[-1], suite+".test_"+test, "-v"]
                and data["inputs"] == hashes and data["output_sha256"] == sha
                and data["cpu"] == data["threads"] == 1 and data["memory"] == "1Gi"
                and data["receipt"].splitlines()[-2:] == ["status 0", sha+"  progress"]
                and "Ran 1 test" in out and out.rstrip().endswith("OK"), test)


def initial(folder, name, n):
    raw = lzma.decompress((folder/(name+".xz")).read_bytes())
    meta = json.loads((folder/"provenance.json").read_bytes(), object_pairs_hook=j.unique)
    receipt = meta["runs"][name]
    require(sha256(raw).hexdigest() == receipt["output_sha256"]
            and receipt["inputs"] == {"solver": meta["solver"]}, name)
    lines = iter(raw.decode().splitlines())
    header = next(lines).split()
    require(header[2:4] == [str(n), str(4*n)], "resolution")
    require(next(lines).startswith("ROW 0 "), "opening time")
    marker = next((row for row in lines if row.startswith("CELLS ")), "")
    require(marker == f"CELLS {n**3}", "selection")
    data = [j.read(lines, kind, i) for kind in ("GAS", "DM") for i in range(n**3)]
    require(next(lines).startswith("STEP 1 "), "extra rows")
    return ([(j.vector(c), c["m"]) for c in data], [j.vector(c, "g") for c in data])


def catalogue(n):
    first = None
    for grid, field, steps in product(("fixed", "planes"), ("zero", "guide"), (32, 64)):
        suffix = f"-warm-{field}-{n}-{steps}"
        name = grid+"-product"
        a, b = initial(MOTION/"product/rows", name+suffix, n)
        x, y = initial(HERE.parent/"rows", name+"-e32"+suffix, n)
        require(a == x, "unmatched opening positions or masses")
        if first is None:
            first = (a, b, y)
        require((a, b, y) == first, "different opening force across equivalent inputs")
    return first


def response(n):
    data, earlier, current = catalogue(n)
    xyz, masses = zip(*data, strict=True)
    count = n**3
    kinds = [s for s in f.NAMES for _ in range(count)]
    require(12/(4*n) > f.LARGE and min(masses) > 0., "cutoff and mass")
    parts, pairs = f.scatter(xyz, masses, kinds)
    rebuilt = [[parts["gas"][i][k]+parts["dm"][i][k] for k in f.AXES] for i in range(2*count)]
    observed = [[b[k]-a[k] for k in f.AXES] for a, b in zip(earlier, current, strict=True)]
    residual = [u[k]-v[k] for u, v in zip(rebuilt, observed, strict=True) for k in f.AXES]
    peak = max(map(abs, residual))
    relative = sqrt(fsum(x*x for x in residual)/fsum(x*x for a in observed for x in a))
    net = max(abs(fsum(m*a[k] for m, a in zip(masses, rebuilt, strict=True))) for k in f.AXES)
    require(peak < 1.e-12 and net < 1.e-14, "acceleration and net force")
    projections = {}
    for i, target in enumerate(f.NAMES):
        subset = slice(i*count, (i+1)*count)
        xs = [p[0] for p in xyz[subset]]
        projections[target] = {
            label: f.mode(xs, [a[0] for a in vec[subset]])
            for label, vec in dict(parts, sum=rebuilt, observed=observed).items()
        }
    return dict(pairs=pairs, maximum_error=peak, relative_rms=relative,
                net_force=net, projections=projections)


def report():
    controls()
    response_change = softening.predicted(1/32)[0]-softening.predicted(1/16)[0]
    return dict(continuum={k: 1.5*w*response_change for k, w in
                           (("gas", .16), ("dm", .84), ("sum", 1.))},
                matched_histories=16, by_resolution={str(n): response(n) for n in (8, 16)})


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
