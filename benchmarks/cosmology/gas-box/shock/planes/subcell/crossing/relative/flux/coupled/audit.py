"""Reconstruct local and global balances independently of the Rust load routine."""
from dataclasses import dataclass
from math import fsum, isfinite, log, log1p
from pathlib import Path
import subprocess

import balance
from piece import GAMMA, TOL, check
from solver import traction


@dataclass
class Result:
    state: list
    pressure: list
    heat: list
    status: str
    iterations: int
    delta: float


def solve(n, rate, old, proposals):
    """Batch independent one-step commands. No next frame goes into its step request."""
    with Path("input").open("w") as stream:
        print(n, rate, len(old), file=stream)
        for step, cells in old.items():
            targets = proposals.get(step, {})
            print(step, len(targets), file=stream)
            for cell in cells:
                print(*cell, file=stream)
            for i, t in sorted(targets.items()):
                print(i, t["work"], t["low"], t["high"], file=stream)
    Path("output").unlink(missing_ok=True)
    name = "material::collision::coupled::one_step"
    result = subprocess.run(["./unit", "--exact", name, "--nocapture"], text=True,
                            capture_output=True, timeout=600)
    check(result.returncode == 0 and "test result: ok. 1 passed; 0 failed" in result.stdout
          and name in result.stdout, "Rust step "+result.stdout[-750:]+result.stderr[-750:])
    solutions = {}
    with Path("output").open() as stream:
        for step in old:
            label, k, status, iterations, residual = next(stream).split()
            check(label == "STEP" and int(k) == step, "Rust step order")
            check(status in ("native", "coupled", "expansion", "bracket", "floor")
                  and (status == "native") == (not proposals.get(step)), "trial inventory")
            cells, pressure, heat = [], [], []
            for i in range(n):
                label, j, x, q, e, p, a = next(stream).split()
                check(label == "CELL" and int(j) == i, "Rust layer order")
                cells.append(tuple(map(float, (x, q, e))))
                pressure.append(float(p))
                heat.append(float(a))
            solutions[step] = Result(cells, pressure, heat, status, int(iterations), float(residual))
        check(next(stream, None) is None, "Rust output trailer")
    return solutions


def energy(cells, i):
    u, v = cells[i][1], cells[(i+1) % len(cells)][1]
    return (u*u+u*v+v*v)/(6*len(cells))+cells[i][2]


def strain(v, a, b):
    """Midpoint nodal closing velocities and excess over the two neighbours."""
    n = len(v)
    widths = [(x+y)/2 for x, y in zip(a, b)]
    closing = [max(0., v[i]-v[(i+1) % n]) if a[i] > b[i] else 0. for i in range(n)]
    rate = [c/h for c, h in zip(closing, widths)]
    extra = [max(0., r-rate[i-1], r-rate[(i+1) % n]) for i, r in enumerate(rate)]
    return [min(c, h*r)**2/(n*h) for c, h, r in zip(closing, widths, extra)]


def bounds(old, result, dt, requests):
    """Compute every energy and momentum inventory with the actual updated midpoint."""
    new, pressure, heat = result.state, result.pressure, result.heat
    n, m = len(old), 1/len(old)
    a, b = balance.widths(old), balance.widths(new)
    before, after = balance.state(old), balance.state(new)
    v = [(x[1]+y[1])/2 for x, y in zip(old, new)]
    dq = [y[1]-x[1] for x, y in zip(old, new)]
    stress = strain(v, a, b)
    faces = [traction(p, m, dt, -dq[i], -dq[(i+1) % n]) for i, p in enumerate(pressure)]
    residual = dict.fromkeys(("drift", "impulse", "work", "ratio_error", "force", "thermal",
                              "local_energy", "edge", "edge_work", "layer_momentum", "requested",
                              "entropy_loss", "heat_error"), 0.)
    entropy, ratios = [], []
    for i, (p, dissipated) in enumerate(zip(pressure, heat)):
        j = (i+1) % n
        i0, i1 = old[i][2], new[i][2]
        check(p > 0 and isfinite(p) and dissipated >= 0 and isfinite(dissipated), "positive force")
        dh = b[i]-a[i]
        check(dissipated == 0 or dh < 0, "compression-only heat")
        secant, rev, _, _, _ = balance.pressure(i0, a[i], b[i], m, dt, artificial=0.)
        scale = (b[i]/a[i])**(1-GAMMA)
        if i in requests and result.status == "coupled":
            target = requests[i]
            check(dh < 0 and target["low"] <= p <= target["high"] and p >= secant,
                  "accepted compression")
            residual["requested"] = max(residual["requested"], abs(i1-i0-target["work"]))
            predicted = -target["work"]/dh
        else:
            predicted = balance.pressure(i0, a[i], b[i], m, dt, artificial=stress[i])[0]
        expected_heat = (p-secant)*(-dh)*(1+scale)/(2*scale)
        ratio = (i1/i0)/scale
        gain = 2*dissipated/((1+scale)*i0)
        entropy.append(m*log1p(gain))
        ratios.append(ratio)
        l, r = faces[i]
        shift = r-faces[j][0]
        inertia = m*(dq[i-1]+4*dq[i]+dq[j])/6
        work = max(abs(fsum((i1, -i0, p*dh))),
                   abs(fsum((i1, -i0, -rev, -2*scale*dissipated/(1+scale)))))
        terms = dict(drift=new[i][0]-old[i][0]-dt*v[i],
                     impulse=inertia-dt*(pressure[i-1]-p), work=work,
                     ratio_error=ratio-1-gain, heat_error=expected_heat-dissipated,
                     force=p-predicted, thermal=max(0., (i0*scale-i1)/m),
                     local_energy=energy(new, i)-energy(old, i)-dt*(l*v[i]-r*v[j]),
                     edge=dt*shift, edge_work=dt*v[j]*shift,
                     layer_momentum=m*(dq[i]+dq[j])/2-dt*(l-r),
                     entropy_loss=min(0., log(ratio)))
        for key, value in terms.items():
            check(isfinite(value), "finite residual")
            residual[key] = max(residual[key], abs(value))
    limits = dict(iterations=result.iterations, delta=result.delta, heat=fsum(heat),
                  min_ratio=min(ratios), **{"max_"+k: residual[k] for k in
                                          ("drift", "impulse", "work", "ratio_error")})
    balance.limits({**after, **limits}, before["energy"])
    residual.update(energy=abs(after["energy"]-before["energy"]),
                    momentum=abs(after["momentum"]-before["momentum"]),
                    entropy=abs(after["entropy"]-before["entropy"]-fsum(entropy)))
    check(max(residual.values()) <= TOL, f"coupled balance {residual}")
    return dict(residual=residual, iterations=result.iterations, delta=result.delta,
                reflection=after["reflection"], min_ratio=min(ratios), min_pressure=after["min_pressure"],
                min_width=after["min_width"], min_internal=min(c[2] for c in new)), (faces, v)


def changes(base, trial, first, second, dt):
    """A changed face energy equals the changed impulse work plus work of moving the old force."""
    fa, va = first
    fb, vb = second
    n = len(va)
    # Integrate each shared edge exactly once, in positive coordinate direction.
    left = [dt*(v[0]-u[0]) for u, v in zip(fa, fb)]
    transfer = [vb[i]*left[i]+dt*fa[i][0]*(vb[i]-va[i]) for i in range(n)]
    peak = 0.
    for i in range(n):
        j = (i+1) % n
        dq = fsum(trial.state[k][1]-base.state[k][1] for k in (i, j))
        de = energy(trial.state, i)-energy(base.state, i)
        peak = max(peak, abs(de-transfer[i]+transfer[j]), abs(dq/(2*n)-left[i]+left[j]))
    check(peak <= TOL, "changed shared impulses and energy")
    return dict(closure=peak, impulse=max(map(abs, left)), work=max(map(abs, transfer)),
                velocity_term=max(abs(dt*p[0]*(v-u)) for p, u, v in zip(fa, va, vb)),
                velocity=max(abs(x[1]-y[1]) for x, y in zip(base.state, trial.state)))
