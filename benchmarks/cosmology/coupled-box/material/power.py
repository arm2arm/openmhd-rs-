#!/usr/bin/env python3
"""Signed time-zero material power and fixed-face mass transport from saved records."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import material as m
from material import A0, check, require


ARCHIVE = Path(__file__).resolve().parents[1] / "common-viscosity"
POLICIES = ("drift", "linear")
REVISION = "9a8442c0b157ac9c8258b2ca078241017c82adfc"
SOURCE = "4e76a9c337861911693c5363f71553ade909e1600a9919ed3b8fd9423fabf891"
BINARY = "1378d19ea13084901f05bce127a3a82984b22968c413a4be7602d3a01b5be767"
PINS = {
    "covariance/rows/provenance.json": "aa4de21ebd1d646bb3f187663f742bfd66509d6945c71238ac085bc4bfa31e84",
    "source-split/results.json": "2b348754cbf10591c1219fd1f2e2e0d07ebd86b4c81a367ef55a4d32950d30cf",
    "check_common.py": "3cc466f52baca8f8885504a91d630e70a334c01de4dbb0189e9925e99107d1ed",
}


def pinned(path, digest):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == digest, "changed input "+path.name)
    return data


def same(previous, current, tag):
    require(previous is None or previous == current, "different initial "+tag)
    return current


def seed(text, n, clock):
    # m.review validates each full history. Its second return per case in
    # m.read is the final state, so explicitly read the initial state here.
    reader = m.Reader(text)
    check(reader.row(f"MATERIAL_V1 {n} {clock} {clock//192}", 3), (m.EPS, m.GAMMA, m.K0), "model")
    labels = [reader.row(f"INITIAL {i}", 6) for i in range(n)]
    state = reader.state(0, n)
    check((state.a,), (A0,), "initial epoch")
    return labels, state


def material_rows(directory):
    meta_bytes = (directory/"provenance.json").read_bytes()
    meta = json.loads(meta_bytes)
    require(meta["revision"] == REVISION and meta["source_tgz_sha256"] == SOURCE
            and meta["binaries"]["sheet-force"] == BINARY
            and (meta["profile"], meta["lto"], meta["codegen_units"]) == ("release", "off", 16),
            "different material build")
    result = m.review(directory)
    cases = {}
    hashes = {}
    for key, (n, clock) in m.CASES.items():
        raw = (directory/(key+".txt")).read_bytes()
        text = m.verified(raw, meta["runs"][key], result["binary"], n, clock)
        cases[n] = same(cases.get(n), seed(text, n, clock), "material data")
        hashes[key] = sha256(raw).hexdigest()
    require(len(set(hashes.values())) == len(m.CASES), "duplicate material output")
    return cases, dict(binary=result["binary"], revision=REVISION, files=hashes,
                       provenance_sha256=sha256(meta_bytes).hexdigest(),
                       accounting_pass=result["accounting_pass"], physical_pass=result["physical_pass"])


def old_inputs(folder):
    # Verify the original manifests and code before importing their readers.
    inputs = {k: pinned(folder/k, digest) for k, digest in PINS.items()}
    jobs = json.loads(inputs["covariance/rows/provenance.json"])["runs"]
    rows = folder/"covariance"/"rows"
    key = jobs["comparison"]
    comparison = json.loads(pinned(rows/"comparison.txt", key["archived_sha256"]))
    pins = json.loads(inputs["source-split/results.json"])["cases"]
    require(comparison["schema"] == "c2-initial-covariance-v1"
            and comparison["archive_sha256"] == PINS["source-split/results.json"]
            and (comparison["a"], comparison["epsilon"]) == (A0, m.EPS)
            and set(comparison["grids"]) == set(map(str, m.SIDES)), "covariance comparison")
    for name in ("review.py", "covariance.py"):
        pinned(folder/"covariance"/name, key["inputs"][name])
    sys.path[:0] = [str(folder/"covariance"), str(folder)]
    import check_common
    import covariance
    import review
    for module, path in ((check_common, "check_common.py"), (covariance, "covariance/covariance.py"),
                         (review, "covariance/review.py")):
        require(Path(module.__file__).resolve() == (folder/path).resolve(), "wrong archive module")
    refs = {}
    for n in m.SIDES:
        digest = jobs[str(n)]["archived_sha256"]
        require(digest == comparison["grids"][str(n)]["sha256"] == key["inputs"][f"{n}.json"],
                "different Fourier input")
        ref = json.loads(pinned(rows/f"{n}.txt", digest))
        require(ref["side"] == n, "swapped reference")
        covariance.limits(ref)
        refs[n] = ref
    return comparison["grids"], refs, pins, check_common.parse, review.first_rates


def old_history(folder, n, policy, ref, pins, parse, rates, previous, hashes):
    history = {}
    clocks = m.CLOCKS + ((3072, 6144, 12288) if n == 16 else ())
    for clock in clocks:
        key = f"{policy}-scaled-{n}-{clock}"
        group = "refinement" if clock <= 1536 else "tail"
        hashes[key] = pins[key]["ledger_sha256"]
        data = pinned(folder/group/(key+".visc"), hashes[key])
        first = parse(data.decode("ascii"), policy, "scaled", n, clock, stop=clock//192)[0]
        previous = same(previous, (first["START"], first["FIELD0"]), "fixed data")
        row = rates(first, ref)
        row["rates"]["flux"] = [f[0]/row["dt"] for f in first["FLUX"]]
        history[clock] = row
    return history, previous


def intercept(coarse, fine):
    dt, half = coarse["dt"], fine["dt"]
    require(0 < half < dt and coarse["rates"].keys() == fine["rates"].keys(), "clock order or rates")
    result = {}
    for name, x in coarse["rates"].items():
        y = fine["rates"][name]
        require(len(x) == len(y) > 0, "missing plane rates")
        result[name] = [b+(b-a)*half/(dt-half) for a, b in zip(x, y)]
    return result


def affine(ql, qr, left, right):
    """Unassembled gravitational loads already include mass, but not a."""
    mean = (ql+qr)/2
    force = A0*(left+right)
    power = A0*(ql*left+qr*right)
    covariance = A0*(qr-ql)*(right-left)/2
    check((power,), (mean*force+covariance,), "material power")
    return mean, force, power, covariance


def power_split(q, material, smooth, sampled):
    mean, fm, pm, cm = material
    fc, pc, cc = smooth
    fs, ps, cs, f0 = sampled
    change = (mean-q)*fm
    uniform = q*(fm-f0)
    target = q*(f0-fs)
    check((pc, ps, pm-ps, pm-pc, pm-q*f0),
          (q*fc+cc, q*fs+cs, change+uniform+target+cm-cs,
           change+uniform+target+cm-cs+ps-pc, change+uniform+cm), "target split")
    return dict(material_force=fm, smooth_force=fc, sampled_force=fs, uniform_force=f0,
                material_minus_uniform_force=fm-f0, material_minus_smooth_force=fm-fc,
                material_power=pm, smooth_power=pc, sampled_power=ps, old_uniform_power=q*f0,
                material_covariance=cm, sampled_covariance=cs, smooth_covariance=cc,
                covariance_minus_sampled=cm-cs, covariance_minus_smooth=cm-cc,
                mean_velocity_change=change, uniform_remainder=uniform,
                uniform_minus_sampled_target=target, sampled_minus_smooth_source=ps-pc,
                material_minus_sampled=pm-ps, material_minus_smooth=pm-pc,
                material_minus_old_uniform=pm-q*f0)


def flux_split(weights, accepted, analytic, local, work, kinetic, power):
    """Local one-sided material rates need not agree across a shared face."""
    def value(j):
        return weights[0]*j[0]+weights[1]*j[1]

    extrapolated, smooth, own = map(value, (accepted, analytic, local))
    pm = power["material_power"]
    tail = power["old_uniform_power"]-kinetic
    terms = (work-extrapolated, extrapolated-smooth, smooth-own, own-pm)
    mismatch = math.fsum((*terms, power["material_covariance"], power["mean_velocity_change"],
                          power["uniform_remainder"], tail))
    check((own, math.fsum(terms), mismatch), (pm, work-pm, work-kinetic), "flux split")
    return dict(work=work, nominal_kinetic=kinetic, work_minus_material=work-pm,
                frozen_accepted=extrapolated, frozen_smooth=smooth, frozen_local=own,
                intercept_remainder=terms[0], accepted_minus_analytic=terms[1],
                analytic_minus_local=terms[2], local_remainder=terms[3],
                nominal_remainder=tail, mismatch=work-kinetic)


def summary(planes, norms):
    require(bool(planes) and min(norms.values()) > 0, "empty comparison or zero norm")
    result = {}
    for name in planes[0]:
        col = [p[name] for p in planes]
        normal = norms["force" if name.endswith("_force") else "power"]
        total = math.fsum(col)
        result[name] = dict(signed=total, signed_ppm=1e6*total/normal,
                            left_half=math.fsum(col[:len(col)//2]),
                            relative_l1=math.fsum(map(abs, col))/normal)
    return result


def common(catalogue, fixed, ref):
    labels, state = catalogue
    start, field = fixed
    n = ref["side"]
    require(all(len(col) == n for col in (labels, state.gas, state.dm, start, field)), "grid size")
    continuous = ref["fields"]["smooth"]
    norms = {k: math.fsum(map(abs, continuous[k])) for k in ("power", "force")}
    powers, faces = [], []
    for i, u in enumerate(state.gas):
        j = (i+1) % n
        lo, hi, old_q, new_q, old_ke, new_ke = labels[i]
        q, qr = ref["q"][i], state.gas[j].q
        mass, momentum, py, pz, energy = start[i]
        g, avg, right, md, xd, qd, gd, pd = field[i]
        left = field[i-1][2]
        point = state.dm[i]
        mean, fm, pm, cm = affine(u.q, qr, u.left, u.right)
        check((mass, mass, momentum, py, pz, point.m, old_ke, new_ke, energy),
              (u.m, ref["mass"][i], mass*q, 0., 0., md, mass*q*q/2,
               u.kinetic, u.internal+old_ke), "old and new integrals")
        check((old_q, new_q, point.x, point.q, point.force/md, point.phi, u.avg, u.phi,
               state.gas[j].phi, fm/(A0*mass)),
              (q, mean, xd, qd, gd, pd, avg, left, right, g), "different initial field", 1e-10)
        check((u.left, u.right, cm, new_ke-old_ke),
              (mass*n*(left-avg), mass*n*(avg-right), A0*mass*n*(qr-u.q)*(2*avg-left-right)/2,
               mass*((mean**2-q**2)/2 + (qr-u.q)**2/24)), "potential loads and variance")

        smooth = tuple(continuous[k][i] for k in ("force", "power", "covariance"))
        sampled = tuple(math.fsum(ref["fields"][s][k][i] for s in ("gas_layers", "dm_points"))
                        for k in ("force", "power", "covariance", "uniform_force"))
        check((fm/(A0*mass),), (sampled[3]/(A0*mass),), "Fourier uniform acceleration", 1e-10)
        powers.append(power_split(q, (mean, fm, pm, cm), smooth, sampled))

        def exact_flux(label):
            # The analytic mass density is continuous at the Eulerian face.
            return m.GAS*math.sqrt(A0)*m.shift(label)/(1+.625*math.cos(math.tau*label))

        faces.append(dict(weights=(A0*(left-avg), A0*(avg-right)),
                          analytic=(exact_flux(lo), exact_flux(hi)), local=(u.rho*u.q, u.rho*qr),
                          old_q=q, material_q=mean, kinetic_shift=new_ke-old_ke,
                          subcell_kinetic=mass*(qr-u.q)**2/24))
    for i, row in enumerate(faces):
        check((row["analytic"][0],), (faces[i-1]["analytic"][1],), "analytic flux continuity")
    for name in ("material_force", "material_power", "material_covariance"):
        col = [p[name] for p in powers]
        sign = -1 if name.endswith("_force") else 1
        check(col, [sign*x for x in reversed(col)], "material reflection")
    return dict(smooth_l1=norms, summary=summary(powers, norms), planes=powers, faces=faces)


def estimate(history, clock, shared, stored):
    norms = shared["smooth_l1"]

    def reduce_pair(t):
        rates = intercept(history[t//2], history[t])
        flux = rates["flux"]
        planes = []
        for i, (power, face) in enumerate(zip(shared["planes"], shared["faces"])):
            term = flux_split(face["weights"], (flux[i-1], flux[i]), face["analytic"], face["local"],
                              rates["work"][i], rates["nominal_power"][i], power)
            planes.append(term)
        return rates, planes

    rates, planes = reduce_pair(clock)
    alternative, previous = reduce_pair(clock//2)
    require(set(stored) == set(rates)-{"flux"}, "missing old rate")
    for key in stored:
        check(rates[key], stored[key], "archived "+key)
    differences = [{k: p[k]-b[k] for k in p} for p, b in zip(planes, previous)]
    return dict(clocks=[clock//2, clock], comparison_clocks=[clock//4, clock//2],
                accepted_right_flux=rates["flux"], planes=planes, summary=summary(planes, norms),
                comparison_right_flux=alternative["flux"], comparison_summary=summary(previous, norms),
                sensitivity=summary(differences, norms))


def review(directory, archive):
    cases, primary = material_rows(directory)
    grids, refs, pins, parse, rates = old_inputs(archive)
    results, hashes = {}, {}
    for n in m.SIDES:
        reference, info = refs[n], grids[str(n)]
        fixed = None
        grid = {}
        for policy in POLICIES:
            history, fixed = old_history(archive, n, policy, reference, pins, parse, rates, fixed, hashes)
            prior = info[policy]
            if "common" not in grid:
                grid["common"] = common(cases[n], fixed, reference)
            shared = grid["common"]
            check(tuple(shared["smooth_l1"][k] for k in ("force", "power")),
                  tuple(prior["matched"]["smooth_l1"][k] for k in ("force", "power")), "old norms")
            require(prior["clocks"] == list(history), "archive clock selection")
            check([r["dt"] for r in history.values()], prior["dt"], "archive durations")
            report = dict(matched=estimate(history, 1536, shared, prior["matched_rates"]))
            if n == 16:
                report["tail"] = estimate(history, 12288, shared, prior["tail_rates"])
            grid[policy] = report
        results[str(n)] = grid
    require(set(hashes) == set(pins) and len(hashes) == 30, "legacy ledger inventory")
    return dict(schema="c2-initial-material-power-v1", a=A0, epsilon=m.EPS,
                material=primary, archive_pins=PINS, ledger_sha256=hashes, grids=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    output = review(args.rows, args.archive)
    print(json.dumps(output, indent=2, allow_nan=False, sort_keys=True))
    sys.exit(0 if output["material"]["physical_pass"] else 1)
