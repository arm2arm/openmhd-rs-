"""Compare frozen periodic point accelerations to a direct sum. See PLAN.md."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from phase import average
from replay import CONTACT, PLATFORMS, Mesh, check, cic, compare, records, require, sha
from verify_pair import PHASE

TRACE_SHA = "e636a67111a1306eec7fda0be994740a0c6536b60343697abf4330f85851caa6"
PHASE_SHA = "8465a135a4f652f5f19a20ec89893622315b0f2e91749bae835bd2984ec5e805"
SIZES = (8, 16, 32, 64)
CASES = ("pairs", "centroid", "volume")
LENGTHS = (1/16, 1/8, 1/4, 3/8)


def rms(a):
    return float(np.sqrt(np.mean(np.sum(a*a, axis=-1))))


def evaluate(binary, mesh, catalogues):
    """Run one batch. Independently recheck CIC acceleration and diagonal removal."""
    stdin = "".join(" ".join(format(a, ".17g") for a in c.ravel())+"\n" for c in catalogues)
    output = subprocess.run([binary, str(mesh.n)], input=stdin, text=True, check=True,
                            stdout=subprocess.PIPE)
    lines = iter(output.stdout.splitlines())
    methods = ["point", "cic"]
    if mesh.n >= 32:
        methods.extend(["tree_cic", "tree_tsc"])
    samples = []
    errors = dict(cic_force=0., cic_energy=0., net_force=0.)
    for c in catalogues:
        mass, x = c[:, 0], c[:, 1:]
        values = {}
        for tag in methods:
            name, u, *raw = next(lines).split()
            require(name == tag and len(raw) == x.size, "force record")
            values[tag] = float(u), np.asarray(raw, dtype=float).reshape(x.shape)
        rows = cic(mesh.n, x)
        a, phi = mesh.solve(rows, mass)
        e = 0.5*mass @ (phi-mesh.particle_self(rows, mass))
        u, g = values["cic"]
        errors["cic_force"] = max(errors["cic_force"], check(a-g, "CIC acceleration"))
        errors["cic_energy"] = max(errors["cic_energy"], check(e-u, "CIC energy"))
        i, j = np.triu_indices(len(c), 1)
        u, f = average(mesh, x[i]-x[j], mass[i]*mass[j])
        force = np.zeros_like(x)
        np.add.at(force, i, f)
        np.add.at(force, j, -f)
        values["mean"] = float(u.sum()), force/mass[:, None]
        for u, g in values.values():
            require(np.isfinite(u) and np.isfinite(g).all(), "nonfinite sample")
            errors["net_force"] = max(errors["net_force"], check(mass @ g, "net force"))
        samples.append(values)
    require(next(lines, None) is None, "unexpected force records")
    return samples, errors


def placements(n):
    phases = np.array([[0, 0, 0], [.5, .5, .5], [.13, .57, .81], [-.125, .27, .49]])
    for r in LENGTHS:
        for d in np.tril(np.ones((3, 3))):
            delta = d*r/np.linalg.norm(d)
            for phase in phases:
                start = (.25+phase/n) if phase[0] >= 0 else (phase/n) % 1
                end = (start+delta) % 1
                require((end[0] < start[0]) == (phase[0] < 0), "periodic placement")
                yield np.column_stack(([.125, .25], np.stack([start, end])))


def pairs(binary, mesh):
    samples, errors = evaluate(binary, mesh, list(placements(mesh.n)))
    result = {}
    invariant = 0.
    for i, length in enumerate(LENGTHS):
        group = samples[12*i:12*(i+1)]
        for tag in ("point", "mean"):
            for k, s in enumerate(group):
                e, a = s[tag]
                u, b = group[k-k % 4][tag]
                invariant = max(invariant, check(e-u, "translation energy"),
                                check(a-b, "translation force"))
        point = np.stack([s["point"][1] for s in group])
        methods = {}
        for tag in group[0]:
            if tag == "point":
                continue
            err = np.stack([s[tag][1] for s in group])-point
            relative = np.linalg.norm(err, axis=-1)/np.linalg.norm(point, axis=-1)
            methods[tag] = dict(relative_rms=rms(err)/rms(point), maximum=float(relative.max()))
        result[str(length)] = methods
    return dict(pairs=result, checks=dict(errors, translation=invariant), samples=len(samples))


def trajectory(binary, mesh, states, prior):
    c = [s["dm"][:, :4] for s in states]
    mass = c[0][:, 0]
    require(len(c) == 3 and all(s.shape == (64, 4) and np.array_equal(s[:, 0], mass)
                                for s in c), "particle census")
    samples, errors = evaluate(binary, mesh, c)
    if mesh.n == 8:
        changes = [rms(s["cic"][1]-s["mean"][1]) for s in samples]
        errors["prior"] = max(check(np.array(changes[i:i+2])-p["rms_acceleration_change"],
                                    "archived acceleration change") for i, p in enumerate(prior))
    paths = {}
    for tag in samples[0]:
        relative = [rms(s[tag][1]-s["point"][1])/rms(s["point"][1]) for s in samples]
        defects = []
        for i in range(2):
            dx = c[i+1][:, 1:]-c[i][:, 1:]
            dx -= np.rint(dx)
            u, a = samples[i][tag]
            v, b = samples[i+1][tag]
            defects.append(float(v-u+np.sum(dx*mass[:, None]*(a+b)*.5)))
        change = samples[-1][tag][0]-samples[0][tag][0]
        truth = samples[-1]["point"][0]-samples[0]["point"][0]
        paths[tag] = dict(relative_rms=relative, energy_change=change, energy_error=change-truth,
                          defects=defects, signed=sum(defects), absolute=sum(map(abs, defects)))
    return dict(methods=paths, checks=errors)


def paths(binary, mesh, law):
    raw = (CONTACT/"traces.json.gz").read_bytes()
    old = PHASE.read_bytes()
    require(sha(raw) == TRACE_SHA and sha(old) == PHASE_SHA, "frozen inputs")
    archive, prior = json.loads(gzip.decompress(raw)), json.loads(old)
    by_platform = {}
    for p in PLATFORMS:
        states, _ = records(archive[p][law].encode("ascii"), Mesh(8))
        by_platform[p] = trajectory(binary, mesh, states, prior[law][p])
    return dict(archive=TRACE_SHA, prior=PHASE_SHA, platforms=by_platform,
                platform_error=compare(*by_platform.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("n", type=int, choices=SIZES)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    mesh = Mesh(args.n)
    binary = args.binary.resolve(strict=True)
    data = pairs(binary, mesh) if args.case == "pairs" else paths(binary, mesh, args.case)
    result = dict(n=args.n, case=args.case, reader=sha(Path(__file__).read_bytes()),
                  plan=sha((HERE/"PLAN.md").read_bytes()), **data)
    print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))


if __name__ == "__main__":
    main()
