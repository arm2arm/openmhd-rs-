"""Separate growth measured from the gas distribution and its nonuniform quadrature."""
import argparse
import cmath
import json
import math
from pathlib import Path

import motion as m
from motion import j, require

HERE = Path(__file__).resolve().parent


def coefficient(masses, centers, factors):
    terms = [2*p*cmath.exp(1j*math.tau*u[0])*q for p, u, q in
             zip(masses, centers, factors, strict=True)]
    return complex(math.fsum(v.real for v in terms), math.fsum(v.imag for v in terms))


def split(raw, n, steps, result):
    # The full histories have already passed authentication and frame parsing.
    lines = raw.decode("ascii").splitlines()
    initial, final = [i for i, line in enumerate(lines) if line.startswith("CELLS ")]
    one = [1.]*(n**3)
    def endpoint(i, step):
        points = m.values(iter([lines[i-1]]), "PLANES", step, 3*n)
        x, h, _ = m.planes(points, n)
        stream = iter(lines[i+1:i+1+n**3])
        gas = [j.read(stream, "GAS", k) for k in range(n**3)]
        total = math.fsum(g["m"] for g in gas)
        return x, h, [g["m"]/total for g in gas]
    x0, h0, p0 = endpoint(initial, 0)
    require(all(dx[0] == 1/n for dx in h0), "initial rectangular widths")
    c0 = coefficient(p0, x0, one)
    x, h, p = endpoint(final, steps)
    v = [math.prod(size) for size in h]
    contrast = [a-b for a, b in zip(p, v, strict=True)]
    def sinc(t):
        return math.sin(math.pi*t)/(math.pi*t)
    factors = [sinc(size[0])/sinc(1/n) for size in h]
    missing = [1-q for q in factors]
    centroid = coefficient(p, x, one)/c0
    integral = coefficient(p, x, factors)/c0
    uniform = coefficient(v, x, missing)/c0
    perturbation = coefficient(contrast, x, missing)/c0
    closure = centroid-integral-uniform-perturbation
    require(abs(closure) <= 1e-11 and abs(uniform-coefficient(v, x, one)/c0) <= 1e-11,
            "quadrature decomposition")
    gas = result["growth"]["gas"]
    for measured, reference in ((centroid, gas), (integral, result["volume_growth"])):
        require(abs(measured-complex(reference["cos"], reference["sin"])) < 1e-11, "endpoint replay")
    return dict(centroid=centroid.real, integral=integral.real, uniform=uniform.real,
                perturbation=perturbation.real, closure=abs(closure), target=gas["target"],
                growth_error=gas["relative_error"], passed=result["passed"],
                guide_response=result.get("volume_flux", {}).get("cos"),
                energy_defect=result["endpoint_defect"])


def compare(profile):
    folder = HERE if profile == "linear" else HERE/profile
    archive = json.loads((folder/"rows/provenance.json").read_bytes(), object_pairs_hook=j.unique)
    require(archive.get("profile", "linear") == profile, "archive identity")
    report = m.summary(m.review(folder/"rows"))
    saved = json.dumps(report, sort_keys=True, indent=2, allow_nan=False)+"\n"
    require((folder/"results.json").read_bytes() == saved.encode(), "stored result")
    samples = {}
    for key, case in m.inventory(archive["through"], profile).items():
        grid, name, n, steps = case
        if not name.startswith("warm-"):
            continue
        raw = m.authenticate(folder/"rows", key, archive["runs"][key], archive["solver"], case)
        samples[key] = split(raw, n, steps, report["cases"][key])
    comparisons = {}
    fixed, moving = m.PROFILES[profile]
    for key in samples:
        if not key.startswith(moving+"-"):
            continue
        suffix = key.removeprefix(moving+"-")
        a, b = samples[fixed+"-"+suffix], samples[key]
        terms = dict(fixed_error=a["integral"]-a["target"],
                     change_in_integral=b["integral"]-a["integral"],
                     uniform=b["uniform"], perturbation=b["perturbation"])
        require(abs(math.fsum(terms.values())-(b["centroid"]-b["target"])) < 1e-11,
                "signed sum")
        comparisons[suffix] = terms
    return dict(passed=report["passed"], through=archive["through"], cases=samples, signed_terms=comparisons)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles", choices=tuple(m.PROFILES), nargs="+")
    args = parser.parse_args()
    print(json.dumps({key: compare(key) for key in args.profiles}, sort_keys=True,
                     indent=2, allow_nan=False))
