"""REANA analysis of the affine control, with the original profile checks."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
import cold
from cold import p, require

TRIALS = ("32-1", "64-1", "64-2")


def analytic():
    # The four equal intervals 0→2, 2→2, 2→0 and 0→0 carry specific
    # kinetic energies 2/3, 2, 2/3 and 0. Their mean velocity is 1.
    v = np.array([0., 2., 2., 0.])
    for u in (-3., 0., 1.):
        exact = p.PART*(5/6 + u + u*u/2)
        for k in range(4):
            observed = cold.affine_kinetic(np.roll(v, k)+u)
            require(abs(observed-exact) < 1e-14, "manufactured linear integral")
    require(abs(p.PART*np.mean(v*v)/2 - cold.affine_kinetic(v) - p.PART/6) < 1e-14,
            "lumped kinetic excess")
    print("PASS analytic linear kinetic integral, periodic shifts and boosts")


def restore(work):
    recorded = json.loads((BASE/"curvature.json").read_bytes())["curvature"]
    manifest = {"runs":{}}
    for case in TRIALS:
        name = "curvature-"+case
        entry = recorded["cases"][case]
        raw = gzip.decompress((BASE/"layers"/(name+".txt.gz")).read_bytes())
        manifest["runs"][name] = dict(output_sha256=entry["sha256"])
        (work/(name+".txt")).write_bytes(raw)
    path = work/"curvature-manifest.json"
    path.write_text(json.dumps(manifest))
    recovered = cold.compare(work, "curvature", path)
    require(recovered["between_failures"] == recorded["between_failures"], "between gates")
    for case in TRIALS:
        new, old = (r["cases"][case] for r in (recovered, recorded))
        require(new["failures"] == old["failures"], case+" gates")
        for a in new["before"]:
            require(abs(new["before"][a]-old["before"][a]) < 1e-12, "earlier heat")
        for a, record in new["profiles"].items():
            for feature, val in record["errors"].items():
                require(abs(val-old["profiles"][a]["errors"][feature]) < 1e-12, feature)
    return recovered


def observe(path, n):
    """Return both sides separately with coordinates in mass and position."""
    lines = iter(path.read_text().splitlines()[1:])
    observed = {}
    for epoch in p.EPOCHS:
        line = next(lines).split()
        require(line[0] == "A" and float(line[1]) == epoch, "epoch")
        cells = np.array([next(lines).split()[1:] for _ in range(n)], dtype=float)
        index, x, v, heat, dark, dv, h = cells.T
        kinetic = cold.affine_kinetic(v)
        excess = p.PART*np.mean(v**2)/2 - kinetic
        require(abs(excess - p.PART*np.mean((v-np.roll(v,1))**2)/12) < 1e-14, "variance")
        key = f"{epoch:.2f}"
        row = dict(gas_kinetic=kinetic, lumped_excess=excess, excess_over_heat=excess/heat.sum())
        observed[key] = row
        if epoch not in p.AFTER:
            continue
        wanted = cold.WANTED[key]
        where, ref = wanted["front_mass"], wanted["front_place"]
        y = np.linspace(0, 1, n//2+1)
        mass = (y[:-1]+y[1:])/2
        for sign, side in ((-1,"left"), (1,"right")):
            ids = np.where(sign*(x+0.5*h)>0)[0][::sign]
            centers = sign*(x[ids]+0.5*h[ids])
            edges = np.append(centers-0.5*h[ids], centers[-1]+0.5*h[ids[-1]])
            speed = -sign*(v[ids]+v[(ids+1)%n])/2
            gas = np.full(n//2, p.PART/n)
            logk = np.log10(heat[ids]/(gas*p.COLD*(n*h[ids])**(1-p.GAMMA)))
            val = p.half(centers, gas, h[ids], gas*speed, heat[ids], gas*logk)
            peak = speed.max()
            i = int(where*len(ids))
            fixed = np.interp(where, y, edges)
            shifted = np.interp(val["front_mass"], y, edges)
            terms = [(fixed-ref)/ref, (shifted-fixed)/ref, (val["front_place"]-shifted)/ref]
            error = val["front_place"]/ref-1
            require(abs(sum(terms)-error)<1e-12, "front displacement")
            row[side] = dict(radius_error=error, mass_error=val["front_mass"]-where,
                             fixed=terms[0], velocity_selection=terms[1], interpolation=terms[2],
                             peak=peak, variation=np.abs(np.diff(speed[mass<where])).sum()/peak,
                             near=[[int(j), speed[j], h[ids[j]], heat[ids[j]]*n/p.PART]
                                   for j in range(max(0,i-2), min(i+3,len(ids)))])
    return observed


def analyze(work, output, manifest):
    baseline = restore(work)
    inputs = json.loads(manifest.read_text())["runs"]
    for case in TRIALS:
        key = "affine-"+case
        raw = gzip.decompress((output/(key+".txt.gz")).read_bytes())
        require(sha256(raw).hexdigest() == inputs[key]["output_sha256"], key+" digest")
        (work/(key+".txt")).write_bytes(raw)
    candidate = cold.compare(work, "affine", manifest)
    metrics = {}
    for law, series in [("curvature",baseline), ("affine",candidate)]:
        for case in TRIALS:
            n = int(case.split("-")[0])
            name = law+"-"+case
            extra = observe(work/(name+".txt"), n)
            metrics[name] = extra
            run = series["cases"][case]
            for a in p.AFTER:
                key = f"{a:.2f}"
                avg = sum(extra[key][s]["radius_error"] for s in ("left","right"))/2
                require(abs(abs(avg)-run["profiles"][key]["errors"]["front_place"])<1e-12,
                        name+" front")
            print(name, "early heat", run["before"], "failures", run["failures"])
        print(law, "between", series["between_failures"], "clock", series["clock"])
    eligible = not candidate["between_failures"] and not any(
        case["failures"] for case in candidate["cases"].values())
    result = dict(affine=candidate, diagnostics=metrics, passed=eligible,
                  reference_sha256=sha256(cold.REFERENCE.read_bytes()).hexdigest())
    print("Applicable 32 and 64 screens", "PASS" if eligible else "FAIL")
    (output/"scores.json").write_text(json.dumps(result, indent=1, allow_nan=False)+"\n")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        if sys.argv[1:] == ["analytic"]:
            analytic()
        elif sys.argv[1:] == ["baseline"]:
            restore(Path(temp))
            print("PASS archived curvature profiles with original failures")
        elif len(sys.argv) == 3:
            analyze(Path(temp), Path(sys.argv[1]), Path(sys.argv[2]))
        else:
            raise SystemExit("use analytic, baseline or ROWS MANIFEST")
