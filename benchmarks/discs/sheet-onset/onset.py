#!/usr/bin/env python3
"""Replay the six finite-amplitude sheets, preserving both kinds of verdict."""
import argparse
import cmath
from functools import lru_cache
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
if (HERE.parent / "sheet-cooled").is_dir():
    sys.path.insert(0, str(HERE.parent / "sheet-cooled"))
import check as cooled

require = cooled.require
G, L, S = cooled.G, cooled.L, cooled.S
N, ENDS, MODES = 128, (6, 12, 18), ("axis", "lead", "phase")
COLUMNS = ("t steps density pressure q reynolds maxwell gravity viscous alpha kinetic magnetic "
           "potential cooled viscous_heat rho_min rho_max p_min p_max budget net_gravity "
           "gravity_balance mean_b centred face variance variance_y blend_work blend_peak").split()


def seed(n, gamma, mode):
    """Sample the prescribed fields in lab coordinates without using any simulation rows."""
    require(mode in MODES, "unregistered mode")
    h, k, c = L/n, 2*math.tau/L, 1.05*math.pi*G
    for j in range(n):
        for i in range(n):
            x, y = (i+0.5)*h-L/2, (j+0.5)*h
            perturb = 0.01*math.cos(k*x)
            mass = h*h*(1+perturb)
            p = c*c*(1/gamma+perturb)
            u, v = 0., 0.01*(2-S)*math.sin(k*x)/k-S*x
            if mode != "axis":
                for m in (3, 6):
                    angle = math.tau*(y-m*x)/L + (math.pi/2 if m == 6 and mode == "phase" else 0)
                    du = 0.02*c*math.cos(angle)/math.hypot(1, m)
                    u, v = u+du, v+m*du
            yield mass, mass*u, mass*v, 0., h*h*p/(gamma-1)+0.5*mass*(u*u+v*v)


@lru_cache(maxsize=3)
def weights(n):
    return [[cmath.exp(-1j*math.tau*k*j/n)/n for j in range(n)] for k in range(n)]


def gravity(rho, n, phase):
    """Direct label-space sums, including both conjugates. The mean is omitted."""
    require(n % 2 == 0 and len(rho) == n*n, "density grid")
    w = weights(n)
    radial = [[sum(a*b for a, b in zip(row, rho[j*n:(j+1)*n])) for j in range(n)]
              for row in w]
    potential, stress = [], []
    for iy, row in enumerate(w):
        if iy == n//2:
            continue
        my = iy if iy < n//2 else iy-n
        for ix, col in enumerate(radial):
            if ix == iy == 0:
                continue
            mx = (ix + phase*my + n//2) % n - n//2
            kx, ky = math.tau*mx/L, math.tau*my/L
            k = math.hypot(kx, ky)
            power = math.pi*G*abs(sum(a*b for a, b in zip(row, col)))**2
            potential.append(-power/k)
            if abs(mx) != n//2:
                stress.append(power*kx*ky/k**3)
    return math.fsum(potential), math.fsum(stress)


def reconstruct(cells, gamma, t, n=N):
    """Independently unboost the conserved integrals at integer shear displacement."""
    h, phase = L/n, int(S*t)
    require(phase == S*t, "nonintegral displacement")
    rho, p, u, v, w = [], [], [], [], []
    for i, (m, px, py, pz, e) in enumerate(cells):
        require(m > 0, "cell mass")
        rho.append(m/h**2)
        p.append((gamma-1)*(e-0.5*(px*px+py*py+pz*pz)/m)/h**2)
        require(p[-1] > 0, "cell pressure")
        u.append(px/m)
        v.append(py/m + S*((i % n+0.5)*h-L/2))
        w.append(pz/m)
    require(len(rho) == n*n, "cell count")

    def mean(values):
        return math.fsum(values)/(n*n)

    def viscosity(i):
        j, x = divmod(i, n)
        dv = v[(j+phase) % n*n+(x+1) % n] - v[(j-phase) % n*n+(x-1) % n]
        du = u[(i+n) % (n*n)] - u[(i-n) % (n*n)]
        return cooled.NU*rho[i]*(S-(dv+du)/(2*h))

    col = [math.fsum(rho[i::n])/n for i in range(n)]
    indices = range(n*n)
    density, pressure = mean(rho), mean(p)
    potential, grav = gravity(rho, n, phase)
    reynolds = mean(rho[i]*u[i]*v[i] for i in indices)
    viscous = mean(viscosity(i) for i in indices)
    return dict(density=density, pressure=pressure, p_min=min(p), p_max=max(p),
                rho_min=min(rho), rho_max=max(rho), potential=potential, gravity=grav,
                q=mean(math.sqrt(gamma*p[i]/rho[i]) for i in indices)/(math.pi*G*density),
                alpha=(reynolds+viscous+grav)/(S*gamma*pressure),
                kinetic=mean(rho[i]*(u[i]**2+v[i]**2+w[i]**2)/2 for i in indices),
                reynolds=reynolds, viscous=viscous,
                variance=mean((r-density)**2 for r in rho),
                variance_y=mean((r-col[i % n])**2 for i, r in enumerate(rho)))


def compare(expected, row):
    errors = {k: abs(row[k]-v) for k, v in expected.items()}
    for key, error in errors.items():
        require(error < 1e-11, f"reconstruction at {row['t']}, {key}: {error}")
    return max(errors.values())


def record(line, index, gamma, previous):
    r = dict(zip(COLUMNS, cooled.numbers(line, "ROW", len(COLUMNS))))
    require(r["t"] == index/16 and r["steps"] == index*16, "clock")
    for field, avg in (("rho", "density"), ("p", "pressure")):
        require(0 < r[field+"_min"] <= r[avg]+1e-13 and r[avg] <= r[field+"_max"]+1e-13
                and r[field+"_min"] <= r[field+"_max"], "extrema")
    require(abs(r["density"]-1) < 1e-10 and r["pressure"] > 0 and r["q"] > 0
            and r["kinetic"] >= 0 and r["variance"] >= 0
            and 0 <= r["variance_y"] <= r["variance"]+1e-13, "state")
    require(all(r[k] == 0 for k in ("magnetic", "maxwell", "mean_b", "centred", "face")), "field")
    require(0 <= r["budget"] < 1e-10 and 0 <= r["net_gravity"] < 1e-10
            and abs(r["gravity_balance"]) < 1e-5, "budget")
    require(abs(r["alpha"] - math.fsum(r[k] for k in cooled.STRESSES)/(S*gamma*r["pressure"]))
            < 1e-11, "alpha")
    if previous is None:
        require(index == 0 and all(r[k] == 0 for k in
                ("cooled", "viscous_heat", "blend_work", "blend_peak")), "initial history")
    else:
        require(r["cooled"] > previous["cooled"] and r["viscous_heat"] >= previous["viscous_heat"],
                "thermal history")
        require(r["blend_peak"] >= 0 and abs(r["blend_work"]-previous["blend_work"])
                <= r["blend_peak"]/16+1e-12, "blend quadrature")
    return r


def window(rows, gamma):
    result = cooled.window(rows, gamma)
    c = result["cooling"]
    require(c > 0, "cooling")

    def integral(k):
        return math.fsum((l[k]+r[k])/32 for l, r in zip(rows, rows[1:]))

    total, azimuthal = integral("variance"), integral("variance_y")
    transport = result["reynolds"]+result["gravity"]
    result.update(transport=transport, transport_over_cooling=S*transport/c,
                  storage_over_cooling=result["storage"]/c, residual_over_cooling=result["residual"]/c,
                  blend_over_cooling=(rows[-1]["blend_work"]-rows[0]["blend_work"]) /
                  (c*(result["end"]-result["start"])), integrated_variance=total,
                  integrated_variance_y=azimuthal, fraction_y=azimuthal/total if total > 0 else None)
    return result


def screen(case, control):
    require((case["start"], case["end"]) == (control["start"], control["end"]), "control window")
    tests = dict(positive_gravity=case["gravity"] > 0, above_viscous=case["transport"] > case["viscous"],
                 above_axis=case["transport"] > control["transport"],
                 structure=case["fraction_y"] is not None and case["fraction_y"] > 0.1)
    return dict(tests=tests, passed=all(tests.values()))


def read(raw, name, mode, end, binary, previous):
    gamma = cooled.GAMMAS[name]
    lines = raw.decode("ascii").splitlines(keepends=True)
    require(lines and lines[0] == f"SHEET_ONSET_V1 {name} {mode} {end} {binary}\n"
            and lines[1].split() == ["COLUMNS", *COLUMNS], "header")
    body = "".join(lines[1:-1]).encode("ascii")
    if end > 6:
        require(previous and body.startswith(previous), "changed history")
    stream = iter(lines[2:-1])
    rows, checkpoints, checks = [], {}, {}
    for i in range(16*end+1):
        row = record(next(stream, ""), i, gamma, rows[-1] if rows else None)
        rows.append(row)
        if i == 0:
            checks[0] = compare(reconstruct(seed(N, gamma, mode), gamma, 0), row)
        elif i % 96 == 0:
            t = i//16
            require(next(stream, "") == f"CELLS {N*N}\n", "cell header")
            cells = (cooled.numbers(next(stream, ""), "CELL", 5) for _ in range(N*N))
            checks[t] = compare(reconstruct(cells, gamma, t), row)
            match = re.fullmatch(r"CHECKPOINT ([0-9a-f]{64})\n", next(stream, ""))
            require(match, "checkpoint")
            checkpoints[t] = match[1]
    require(next(stream, None) is None and lines[-1] == f"COMPLETE {checkpoints[end]}\n", "trailer")
    intervals = [(i, i+1) for i in range(end)] + [(i, i+6) for i in range(0, end, 6)]
    intervals += [(0, i) for i in range(12, end+1, 6)]
    windows = {f"{a}-{b}": window(rows[a*16:b*16+1], gamma) for a, b in intervals}
    contrast = {k: [r[k+"_max"]/r[k+"_min"] for r in rows] for k in ("rho", "p")}
    info = dict(samples=len(rows), checkpoints=checkpoints, reconstruction_max=checks,
                first_contrast={k: next((i/16 for i, r in enumerate(v) if r >= 1.25), None)
                                for k, v in contrast.items()},
                max_contrast={k: max(v) for k, v in contrast.items()},
                max_blend_peak=max(r["blend_peak"] for r in rows),
                max_budget=max(r["budget"] for r in rows),
                max_gravity_error=max(abs(r["gravity_balance"]) for r in rows),
                windows=windows, passed=all(w["passed"] for w in windows.values()))
    return info, body


def packet(directory, key, job, binary, name, mode, end):
    packed = (directory/(key+".txt.gz")).read_bytes()
    require(job["return_code"] == 0 and job["inputs"] == {"solver": binary}
            and job["args"] == ["timeout", "1800", "./solver", name, mode, str(end)]
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi"
            and job["compression"] == "gzip" and job["trailing_lfs_removed"] in (0, 1)
            and sha256(packed).hexdigest() == job["archived_sha256"], "receipt")
    raw = gzip.decompress(packed)
    require(sha256(raw+b"\n"*job["trailing_lfs_removed"]).hexdigest() == job["output_sha256"],
            "output digest")
    return raw


def review(directory, end):
    meta = json.loads((directory/"provenance.json").read_bytes())
    binary = meta["binaries"]["sheet-onset"]
    require(re.fullmatch("[0-9a-f]{64}", binary) and end in ENDS, "executable or endpoint")
    cases, history, tests = {}, {}, {}
    for stop in ENDS:
        if stop > end:
            break
        for name in cooled.GAMMAS:
            for mode in MODES:
                k = f"{name}-{mode}-{stop}"
                raw = packet(directory, k, meta["runs"][k], binary, name, mode, stop)
                cases[k], history[name, mode] = read(raw, name, mode, stop, binary, history.get((name, mode)))
                if stop > 6 and mode != "axis":
                    interval = f"{stop-6}-{stop}"
                    tests[k] = screen(cases[k]["windows"][interval],
                                      cases[f"{name}-axis-{stop}"]["windows"][interval])
    numerical = all(case["passed"] for case in cases.values())
    transport = all(t["passed"] for t in tests.values()) if end == 18 else None
    return dict(through=end, binary=binary, numerical=numerical, transport=transport,
                cases=cases, screens=tests, passed=numerical and transport is not False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=ENDS, type=int, required=True)
    args = parser.parse_args()
    report = review(args.rows, args.through)
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    sys.exit(0 if report["passed"] else 1)
