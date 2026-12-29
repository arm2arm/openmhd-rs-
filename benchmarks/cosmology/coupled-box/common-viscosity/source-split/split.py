#!/usr/bin/env python3
"""Measure nominal gas work and the reflected correction on frozen C2 layer histories."""

from hashlib import sha256
import json
import math
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "refinement": {
        "provenance.json": "3249ba2b5900c6eefcdb2237932ac05da71b2ea9c626b34968697a2214386acf",
        "linux-audit.txt": "45a6c34fcf50947db4cfa331c4c6a2c35693f4ed5a93a99a423989a6afd79199",
    },
    "tail": {
        "provenance.json": "be68bf00ad5b37fc9ebf3391696ee790955d0dac3808270e5d3ced67840c26ca",
        "results.json": "f8ec5747bedb81ab2610ba09a1fd56978c51bfb144a015f3ec69569fa3f85114",
    },
}
GAMMA = 5/3
ENERGIES = ("work", "nominal_kinetic", "transport", "curvature", "centering",
            "nominal_residual", "correction_energy", "corrected_residual")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def close(x, y, label, tol=1e-14):
    require(abs(x-y) < tol, f"{label}: {x} vs {y}")


def pinned(path, digest):
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == digest, f"changed archive: {path.name}")
    return raw


def receipt(folder, name, job, binary, case, policy, n, clock):
    """Match the exact executable invocation and both raw streams to both receipts."""
    threads = 8 if n == 64 else 4
    args = ["./solver", "--infall", "--threads", str(threads)]
    if policy == "linear":
        args.append("--limited-linear")
    args.extend(["--paired-impulse", "--common-viscosity", "scaled", "exchange.visc",
                 str(n), str(clock), "0.0625", "--stop-at-step", str(clock//192)])
    require(job["return_code"] == 0 and job["inputs"]["solver"] == binary and job["args"] == args
            and job["threads"] == job["cpu"] == threads, f"{name}: wrong solver receipt")
    require(job["archived_sha256"] == job["output_sha256"] == case["csv_sha256"]
            and job["trailing_lfs_removed"] == 0 and job["ledger_sha256"] == case["ledger_sha256"],
            f"{name}: mismatched hashes")
    return (pinned(folder / f"{name}.csv", case["csv_sha256"]),
            pinned(folder / f"{name}.visc", case["ledger_sha256"]))


def normalization(start, pressure, analytic, recorded):
    """Recover the initial thermal energy from independent primitive and integral data."""
    n = len(start)
    require(n == len(pressure) > 0 and all(p > 0 for p in pressure), "initial pressure")
    thermal = []
    for mass, jx, jy, jz, energy in start:
        require(mass > 0, "initial mass")
        heat = energy-(jx*jx+jy*jy+jz*jz)/(2*mass)
        require(heat > 0, "initial thermal energy")
        thermal.append(heat)
    total = math.fsum(thermal)
    for value in (math.fsum(pressure)/((GAMMA-1)*n), analytic, recorded):
        close(value, total, "initial thermal energy")
        close(value/total, 1., "initial thermal normalization", 1e-10)
    return total


def terms(width, dt, left, right, psi_left, phi, psi_right, accel, jbar, kinetic):
    """Positive face transfers point in increasing x, including through the seam."""
    close((psi_left-psi_right)/width, accel, "potential gradient", 1e-10)
    work = left*(psi_left-phi) + right*(phi-psi_right)
    transport = accel*(width*(left+right)/2 - dt*jbar)
    curvature = (left-right)*((psi_left+psi_right)/2-phi)
    centering = dt*accel*jbar-kinetic
    residual = work-kinetic
    error = residual-math.fsum((transport, curvature, centering))
    close(error, 0., "work split")
    return dict(work=work, nominal_kinetic=kinetic, transport=transport, curvature=curvature,
                centering=centering, nominal_residual=residual, split_error=error)


def impulses(m0, j0, m1, j1, opening, nominal, actual):
    """Opening and nominal closing half-impulse states, then exact kinetic correction."""
    require(m0 > 0 and m1 > 0, "kick mass")
    p0, p1 = j0+opening/2, j1+nominal/2
    debit = opening*p0/m0
    kinetic = debit+nominal*p1/m1
    change = actual-nominal
    correction = change*(j1+nominal+change/2)/m1
    close(kinetic+correction, debit+actual*(j1+actual/2)/m1, "kinetic correction")
    return (p0+p1)/2, debit, kinetic, change, correction


def plane(step, i):
    a, b, opening, dt, closing = step["STEP"]
    m0, j0 = step["START"][i][:2]
    m1, j1 = step["AFTER"][i][:2]
    n = len(step["START"])
    g0, g1 = step["FIELD0"][i][0], step["FIELD1"][i][0]
    left, right = step["FLUX"][i-1][0], step["FLUX"][i][0]
    close(m1-m0, left-right, "accepted mass")
    first = m0*opening*g0
    nominal = m1*closing*g1
    actual = step["KICK"][i][2]
    close(step["OPEN"][i][1]-j0, first, "opening momentum")
    close(step["FINAL"][i][1]-j1, actual, "closing momentum")
    jbar, debit, kinetic, change, correction = impulses(m0, j0, m1, j1, first, nominal, actual)

    def effective(idx, field):
        return (a*step["FIELD0"][idx][field]+b*step["FIELD1"][idx][field])/2

    values = terms(1/n, dt, left, right, effective(i-1, 2), effective(i, 1), effective(i, 2),
                   effective(i, 0), jbar, kinetic)
    work = values["work"]
    for measured, expected in zip(step["KICK"][i], (debit, nominal, actual, work-debit, work)):
        close(measured, expected, "kick ledger")
    residual = values["nominal_residual"]-correction
    close(residual, 0., "reflected heat")
    values.update(nominal=nominal, actual=actual, change=change, correction_energy=correction,
                  corrected_residual=residual, transported=abs(right))
    return values


def l1(items):
    return math.fsum(map(abs, items))


def reduce_step(step, csv):
    n = len(step["START"])
    values = [plane(step, i) for i in range(n)]
    for key, field in (("original_heat_l1", "nominal_residual"),
                       ("corrected_heat_l1", "corrected_residual"),
                       ("closing_impulse_l1", "nominal"), ("impulse_change_l1", "change")):
        close(csv[key], l1(v[field] for v in values), key)
    imbalance = l1(values[i]["change"]+values[n-1-i]["change"] for i in range(n//2))
    close(imbalance, csv["impulse_imbalance_l1"], "imbalance receipt")
    close(imbalance, 0., "net reflected impulse")
    close(math.fsum(v["transported"] for v in values), csv["mass_transport"], "face mass")
    close(math.fsum(v["work"] for v in values), csv["face_work"], "accepted work")
    return values


def measure(c, r, folder, name, policy, n, clock, ledger, case):
    csv_path = folder / f"{name}.csv"
    data = c.rows(csv_path, clock//192)
    expected = r.BASE + r.WORK + [f"{k}_{i}" for i in range(n) for k in r.PROFILE]
    require(list(data[0]) == expected and data[0]["tau"] == 0
            and all(data[0][k] == 0 for k in r.WORK), "wrong CSV or initial work")
    steps = c.parse(ledger.decode(), policy, "scaled", n, clock, stop=clock//192)
    close(data[-1]["a"], r.END, "common endpoint")
    require(float(ledger.splitlines()[0].split()[-1]) == r.portable_k0(), "wrong K0")
    gas, dm, _ = r.smooth(n)
    r.seed(steps[0], gas, dm)
    analytic = r.portable_k0()*math.fsum((n*u[0])**GAMMA for u in gas)/((GAMMA-1)*n)
    initial = normalization(steps[0]["START"], [data[0][f"pressure_{i}"] for i in range(n)],
                            analytic, case["initial_thermal"])
    report, _ = c.review_steps(csv_path, folder / f"{name}.visc", "scaled", n, steps, data,
                               verify_bounds=r.verified_bounds)
    require(report["physical_pass"] == case["physical_pass"] and report["physical_pass"]
            and all(report[k] == case[k] for k in ("csv_sha256", "ledger_sha256")),
            f"{name}: previous physical controls or files changed")
    close(report["fraction_thermal"], case["fraction_thermal"], "exchange heat fraction")
    rows = [v for j, step in enumerate(steps, 1) for v in reduce_step(step, data[j])]
    scale = 1e6/initial
    signed = {k: scale*math.fsum(v[k] for v in rows) for k in ENERGIES}
    absolute = {k: scale*l1(v[k] for v in rows) for k in ENERGIES}
    momentum = {k: l1(v[k] for v in rows) for k in ("nominal", "actual", "change")}
    require(momentum["nominal"] > 0, "no closing impulse")
    return dict(side=n, clock=clock, steps=len(steps), csv_sha256=case["csv_sha256"],
                ledger_sha256=case["ledger_sha256"], initial_thermal=initial,
                transported_mass=math.fsum(v["transported"] for v in rows),
                exchange_ppm=scale*report["dissipated"], signed_ppm=signed, l1_ppm=absolute,
                closing_impulse_l1=momentum, relative_change=momentum["change"]/momentum["nominal"],
                maximum_split_error=max(abs(v["split_error"]) for v in rows))


def audit():
    # Keep the algebraic controls independent of the larger field/ledger replay.
    sys.path.insert(0, str(ROOT))
    import check_common as c
    import refinement as r

    cases, sources, overlaps = {}, {}, []
    for study, pins in PINS.items():
        folder = ROOT / study
        files = {path: json.loads(pinned(folder / path, digest)) for path, digest in pins.items()}
        provenance = files.pop("provenance.json")
        archive = next(iter(files.values()))
        require(archive["accounting_pass"] and archive["physical_pass"]
                and archive["clock_pass"] == (study == "tail"), "changed study decisions")
        binary = provenance["binaries"]["sheet-force"]
        sources[study] = dict(revision=provenance["revision"], binary=binary, files=pins,
                              clock_pass=archive["clock_pass"])
        sides, clocks = ((16, 32, 64), (192, 384, 768, 1536)) if study == "refinement" else (
            (16,), (1536, 3072, 6144, 12288))
        controls = {r.key(p, n, t): (p, n, t) for p in ("drift", "linear")
                    for n in sides for t in clocks}
        require({p.name for p in folder.iterdir() if p.suffix in (".csv", ".visc")}
                == {f"{name}.{ext}" for name in controls for ext in ("csv", "visc")},
                f"{study}: incomplete or unexpected files")
        for name, (policy, n, clock) in controls.items():
            case = archive["cases"][name]
            csv, ledger = receipt(folder, name, provenance["runs"][name], binary, case, policy, n, clock)
            if name in cases:
                require(csv == (ROOT / "refinement" / f"{name}.csv").read_bytes()
                        and ledger == (ROOT / "refinement" / f"{name}.visc").read_bytes(),
                        f"{name}: changed replay")
                overlaps.append(name)
            else:
                cases[name] = measure(c, r, folder, name, policy, n, clock, ledger, case)
    require(len(cases) == 30 and len(overlaps) == 2, "wrong study overlap")
    return dict(schema="c2-layer-source-split-v1", a=r.END, softening=1/16, sources=sources,
                byte_identical=overlaps, intervals=sum(r["steps"] for r in cases.values()),
                plane_intervals=sum(r["steps"]*r["side"] for r in cases.values()),
                cases=cases)


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, allow_nan=False))
