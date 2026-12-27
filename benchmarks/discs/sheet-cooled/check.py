#!/usr/bin/env python3
"""Replay the signed cooled-sheet modes and homogeneous shear controls."""

import argparse
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
import re


GAMMAS = {"g2": 2., "g53": 5/3}
L, K, S, G = 8., math.pi/2, 1.5, 0.2
BETA, NU, CHI = 20., 0.001, 0.06
CS2 = (1.05 * math.pi * G)**2
HEAT = NU*S*S
MODES = "dc ds uc us vc vs pc ps".split()
STRESSES = "reynolds maxwell gravity viscous".split()
COLUMNS = ("t steps dc ds uc us vc vs pc ps outside density pressure q reynolds "
           "maxwell gravity viscous alpha kinetic magnetic potential cooled viscous_heat "
           "rho_min rho_max p_min p_max budget net_gravity gravity_balance mean_b centred face").split()
NULLS = [(32, "null"), (32, "fixed")]
WAVES = [(n, "wave") for n in (16, 32, 64)] + [(32, "half"), (32, "weak")]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def factor(dt):
    z = dt / BETA
    return z / (2 * math.sinh(z/2))


def background(gamma, t, dt=None, fixed=False):
    """Continuum for the wave ODE, or exact split-step background at dt."""
    steady = (gamma-1) * BETA * HEAT
    if dt is not None:
        steady *= factor(dt)
    if fixed:
        return steady
    return steady + (CS2/gamma - steady) * math.exp(-t/BETA)


def omega2(gamma, t):
    return 1 + gamma*background(gamma, t)*K*K - math.tau*G*K


def rhs(t, state, gamma):
    d, u, v, p = state
    base = background(gamma, t)
    viscous = NU * (S*S*d - 2*S*K*v)
    conduction = -CHI*K*K * (p - base*d)
    return (-K*u, 2*v + K*p - math.tau*G*d - 4*NU*K*K*u/3,
            -(2-S)*u + NU*K*(S*d - K*v),
            -gamma*base*K*u - p/BETA + (gamma-1)*(viscous + conduction))


def integrate(gamma, rate):
    """Classical RK4 with exact time dependence of the laminar state."""
    y = (1., 0., (2-S)/K, CS2)
    yield y
    h = 1/rate
    for step in range(6*rate):
        t = step*h

        def shifted(slope, delta):
            return tuple(x + delta*f for x, f in zip(y, slope))

        a = rhs(t, y, gamma)
        b = rhs(t+h/2, shifted(a, h/2), gamma)
        c = rhs(t+h/2, shifted(b, h/2), gamma)
        d = rhs(t+h, shifted(c, h), gamma)
        y = shifted((i + 2*j + 2*k + l for i, j, k, l in zip(a, b, c, d)), h/6)
        if (step+1) % (rate//16) == 0:
            yield y


@lru_cache(maxsize=None)
def reference(gamma):
    a, b = [list(integrate(gamma, rate)) for rate in (512, 1024)]
    require(len(a) == len(b) == 97 and all(abs(x-y) < 1e-9 for u, v in zip(a, b)
                                           for x, y in zip(u, v)), "RK4 refinement")
    require(b[1][0] < 1 < b[-1][0] and omega2(gamma, 0) > 0 > omega2(gamma, 6),
            "reference does not span the registered onset")
    return [(d, 0., 0., u, 0., v, p, 0.) for d, u, v, p in b]


def null_state(gamma, t, fixed):
    p = background(gamma, t, 1/128, fixed)
    initial = background(gamma, 0, 1/128, fixed)
    return dict(density=1., rho_min=1., rho_max=1., pressure=p, p_min=p, p_max=p,
                q=math.sqrt(gamma*p)/(math.pi*G), reynolds=0., gravity=0.,
                viscous=NU*S, alpha=NU/(gamma*p), kinetic=0., potential=0.,
                cooled=HEAT*t - (p-initial)/(gamma-1), viscous_heat=HEAT*t,
                outside=0., **dict.fromkeys(MODES, 0.))


def endpoint(cells, gamma, n, dt, eps, fixed, row):
    """Independent signed projections from integrated lab-frame quantities."""
    require(len(cells) == n*n, "endpoint inventory")
    base = background(gamma, row["t"], dt, fixed)
    scale = eps if eps else 1.
    h = L/n
    data = []
    for i, (m, mx, my, mz, e) in enumerate(cells):
        require(m > 0, "nonpositive endpoint mass")
        x = (i % n + 0.5)*h - L/2
        p = (gamma-1)*(e - (mx*mx+my*my+mz*mz)/(2*m))/(h*h)
        require(p > 0, "nonpositive endpoint pressure")
        fields = ((m/(h*h)-1)/scale, mx/(m*scale), (my/m+S*x)/scale, (p-base)/scale)
        data.append((math.cos(K*x), math.sin(K*x), fields, mz/(m*scale)))
    weight = 2/len(data)
    mode = [weight * math.fsum(item[j]*item[2][f] for item in data)
            for f in range(4) for j in (0, 1)]
    spill = math.fsum(w*w + sum((q-mode[2*j]*c-mode[2*j+1]*s)**2
                                  for j, q in enumerate(values))
                      for c, s, values, w in data)
    error = max(abs(row[key]-v) for key, v in
                zip(MODES+["outside"], mode+[math.sqrt(weight*spill)]))
    require(error < 1e-8, "endpoint projection")
    return error


def numbers(line, marker, count):
    parts = line.split()
    require(len(parts) == count+1 and parts[0] == marker, f"invalid {marker} record")
    fields = list(map(float, parts[1:]))
    require(all(map(math.isfinite, fields)), f"nonfinite {marker}")
    return fields


def receipt(raw, job, binary, name, n, mode):
    require(re.fullmatch("[0-9a-f]{64}", binary) and
            job["args"] == ["timeout", "900", "./solver", name, str(n), mode] and
            job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi" and
            job["inputs"]["solver"] == binary and job["return_code"] == 0 and
            sha256(raw).hexdigest() == job["archived_sha256"] and
            job["trailing_lfs_removed"] in (0, 1) and
            sha256(raw + b"\n"*job["trailing_lfs_removed"]).hexdigest() == job["output_sha256"],
            "receipt mismatch")


def vector(r):
    return tuple(r[k] for k in MODES)


def read(raw, name, n, mode, binary):
    gamma = GAMMAS[name]
    rate = {"half": 256, "faint": 256, "quarter": 512}.get(mode, 128)
    fixed = mode == "fixed"
    eps = 0. if mode in ("null", "fixed") else (5e-6 if mode in ("weak", "faint") else 1e-5)
    count = 17 if fixed else 97
    lines = raw.decode("ascii").splitlines()
    require(len(lines) == count + n*n + 4 and
            lines[0] == f"SHEET_COOLED_V1 {name} {n} {mode} {binary}" and
            lines[1].split() == ["COLUMNS", *COLUMNS] and
            lines[count+2] == f"CELLS {n*n}" and
            re.fullmatch("COMPLETE [0-9a-f]{64}", lines[-1]), "history format")
    rows = []
    for i, line in enumerate(lines[2:2+count]):
        r = dict(zip(COLUMNS, numbers(line, "ROW", len(COLUMNS))))
        require(r["t"] == i/16 and r["steps"] == i*rate//16, "sample clock")
        rows.append(r)
    initial = reference(gamma)[0] if eps else (0.,)*8
    require(max(map(abs, (a-b for a, b in zip(vector(rows[0]), initial)))) < 1e-8 and
            0 <= rows[0]["outside"] < 1e-8 and
            abs(rows[0]["pressure"] - background(gamma, 0, 1/rate, fixed)) < 1e-10,
            "initial state")
    cells = [numbers(line, "CELL", 5) for line in lines[3+count:-1]]
    error = endpoint(cells, gamma, n, 1/rate, eps, fixed, rows[-1])
    return rows, error, lines[-1].split()[1]


def window(rows, gamma):
    def mean(k):
        return (math.fsum(r[k] for r in rows[1:-1]) + (rows[0][k]+rows[-1][k])/2)/(len(rows)-1)

    def energy(r):
        return r["pressure"]/(gamma-1) + r["kinetic"] + r["potential"] + r["magnetic"]

    start, end = rows[0], rows[-1]
    t = end["t"]-start["t"]
    out = {k: mean(k) for k in STRESSES + ["pressure", "q", "alpha"]}
    power = S*math.fsum(out[k] for k in STRESSES)
    cooling = (end["cooled"]-start["cooled"])/t
    storage = (energy(end)-energy(start))/t
    law = out["pressure"]/((gamma-1)*BETA)
    residual = storage+cooling-power
    out.update(start=start["t"], end=end["t"], shear_power=power, cooling=cooling,
               storage=storage, cooling_law=law, residual=residual,
               weighted=power/(S*S*gamma*out["pressure"]),
               prediction=4/(9*gamma*(gamma-1)*BETA),
               passed=cooling > 0 and abs(law/cooling-1) < 0.001 and abs(residual) < 0.1*cooling)
    return out


def inspect(rows, gamma, mode):
    failures = []
    for i, r in enumerate(rows):
        def check(ok, label):
            if not ok:
                failures.append([r["t"], label])

        for field in ("rho", "p"):
            lo, hi = r[field+"_min"], r[field+"_max"]
            check(0 < lo <= hi < 1.25*lo, field+" range")
        check(abs(r["density"]-1) < 1e-10 and r["pressure"] > 0 and r["q"] > 0
              and r["kinetic"] >= 0 and r["outside"] >= 0, "state")
        check(0 <= r["budget"] < 1e-10 and 0 <= r["net_gravity"] < 1e-10
              and abs(r["gravity_balance"]) < 1e-5, "budget")
        check(all(r[k] == 0 for k in ("magnetic", "maxwell", "mean_b", "centred", "face")),
              "field")
        check(abs(r["alpha"] - math.fsum(r[k] for k in STRESSES)/(S*gamma*r["pressure"]))
              < 1e-11, "alpha")
        if i:
            check(r["cooled"] > rows[i-1]["cooled"] and
                  r["viscous_heat"] >= rows[i-1]["viscous_heat"], "loss or heat")
        else:
            check(r["cooled"] == r["viscous_heat"] == 0, "initial history")
        if mode in ("fixed", "null"):
            for k, expected in null_state(gamma, r["t"], mode == "fixed").items():
                check(abs(r[k]-expected) < 1e-10, "laminar "+k)
    windows = [window(rows[j:j+17], gamma) for j in range(0, len(rows)-1, 16)]
    if len(windows) > 1:
        windows.append(window(rows, gamma))
    return dict(passed=not failures and all(w["passed"] for w in windows),
                sample_failures=failures, windows=windows,
                max_budget=max(r["budget"] for r in rows),
                max_abs_gravity_balance=max(abs(r["gravity_balance"]) for r in rows))


def distance(series, other, norm):
    require(len(series) == len(other), "wave history length")
    return math.sqrt(math.fsum(math.dist(x, y)**2 for x, y in zip(series, other)))/norm


def convergence(gamma, histories):
    ref = reference(gamma)
    norm = math.sqrt(math.fsum(x*x for row in ref for x in row))
    series = {key: list(map(vector, rows)) for key, rows in histories.items()}
    errors = [distance(series[n, "wave"], ref, norm) for n in (16, 32, 64)]
    a, b, c = errors
    order = math.log2(a/c)/2 if a > 0 and c > 0 else None
    changes = {mode: distance(series[32, mode], series[32, "wave"], norm)
               for mode in ("half", "weak")}
    leakage = [math.sqrt(math.fsum(r["outside"]**2 for r in histories[n, "wave"]))/norm
               for n in (16, 32, 64)]
    fine = series[64, "wave"]
    final = abs(fine[-1][0]/ref[-1][0]-1)
    return dict(passed=a > b > c > 0 and order >= 1.5 and c < 0.05 and leakage[-1] < 0.05
                and max(changes.values()) < 0.002 and final < 0.05 and fine[1][0] < 1 < fine[-1][0],
                mode_errors=errors, order=order, outside_fractions=leakage,
                differences_32=changes, final_relative_error=final,
                reference_final=ref[-1][0], reference_minimum_time=min(range(97), key=lambda i: ref[i][0])/16,
                first_negative_adiabatic_proxy=next(i/16 for i in range(97) if omega2(gamma, i/16) < 0))


def review(folder, nulls=False):
    meta = json.loads((folder/"provenance.json").read_bytes())
    binary = meta["binaries"]["sheet-cooled"]
    reports, ladders = {}, {}
    for name, gamma in GAMMAS.items():
        histories = {}
        for n, mode in NULLS + ([] if nulls else WAVES):
            key = f"{name}-{n}-{mode}"
            raw = (folder/(key+".txt")).read_bytes()
            receipt(raw, meta["runs"][key], binary, name, n, mode)
            rows, error, digest = read(raw, name, n, mode, binary)
            result = inspect(rows, gamma, mode)
            result.update(endpoint_projection_error=error, checkpoint=digest, sha256=sha256(raw).hexdigest())
            if (n, mode) in WAVES:
                histories[n, mode] = rows
                result.update(final_D=rows[-1]["dc"], minimum_D_time=min(rows, key=lambda r: r["dc"])["t"])
            reports[key] = result
        if not nulls:
            ladders[name] = convergence(gamma, histories)
    return dict(passed=all(r["passed"] for r in [*reports.values(), *ladders.values()]),
                binary=binary, nulls_only=nulls, cases=reports, comparison=ladders)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--nulls", action="store_true")
    args = cli.parse_args()
    result = review(args.folder, args.nulls)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(int(not result["passed"]))
