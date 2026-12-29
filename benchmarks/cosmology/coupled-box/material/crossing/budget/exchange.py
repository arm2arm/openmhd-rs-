"""Finite-window mechanics for material layers. No time evolution or force solve."""
from math import expm1, fsum, isfinite, log, log1p, sqrt


GAMMA = 5/3
MECH = 1e-11
TERMS = ("gravity", "reversible", "compression", "inertia")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def residual(value, tol, label):
    require(isfinite(value) and abs(value) <= tol, label)
    return abs(value)


def contents(gas, lo, hi):
    """Fixed labels, with exact integration of the linear velocity."""
    require(0 <= lo < hi <= len(gas), "material range")
    p, e = [], []
    for i in range(lo, hi):
        cell = gas[i]
        u, v = cell.q, gas[(i+1) % len(gas)].q
        p.append(cell.m*(u+v)/2)
        e.append(cell.internal+cell.m*(u*u+u*v+v*v)/6)
    return fsum(p), fsum(e)


def pressures(u, v, drift):
    """Return reversible and extra pressure, entropy source and largest local mismatch."""
    require(u.m == v.m and all(isfinite(x) and x > 0 for x in
            (drift, u.m, u.h, v.h, u.internal, v.internal, u.p, v.p)), "thermodynamic state")
    dh = v.h-u.h
    r = (v.h/u.h)**(1-GAMMA)
    rev = (-u.internal*expm1((1-GAMMA)*log1p(dh/u.h))/dh if dh
           else (GAMMA-1)*u.internal/u.h)
    extra = 2*u.m/(u.h+v.h)*max(0., -dh/drift)**2
    add = 2*r*extra/(1+r)
    gain = log1p(-2*extra*dh/((1+r)*u.internal))
    ds = residual(log(v.p/u.p)+GAMMA*log(v.h/u.h)-gain, 1e-10, "log entropy")
    di = residual(fsum([v.internal, -u.internal, (rev+add)*dh]), MECH, "thermal update")
    require(rev > 0 and add >= 0 and gain >= 0, "compression sign")
    return rev, add, u.m*gain, ds, di


def step(old, new, drift, kick, loads):
    """Reconstruct two independent tractions at each face from the native path loads."""
    n = len(old)
    require(n == len(new) == len(loads) and n >= 4 and n % 2 == 0
            and isfinite(kick) and kick >= 0, "layer inventory or kick")
    dq = [v.q-u.q for u, v in zip(old, new)]
    vel = [(u.q+v.q)/2 for u, v in zip(old, new)]
    edges = [(u.x+v.x)/2 for u, v in zip(old, new)]
    edges.append(edges[0]+1)
    left, right, gravity, production = [], [], [], []
    worst = dict(drift=0., pressure=0., log_entropy=0., internal=0., traction=0.,
                 momentum=0., energy=0.)
    for i, (u, v, force) in enumerate(zip(old, new, loads)):
        j = (i+1) % n
        a, b, weight, ds, di = pressures(u, v, drift)
        for state in (old, new):
            c = state[i]
            residual(state[j].x+(j == 0)-c.x-c.h, 1e-14, "geometric width")
            residual(c.p*c.h/(GAMMA-1)-c.internal, 1e-14, "pressure integral")
        worst["drift"] = max(worst["drift"],
                             residual(v.x-u.x-drift*vel[i], MECH, "nodal drift"))
        worst["log_entropy"] = max(worst["log_entropy"], ds)
        worst["internal"] = max(worst["internal"], di)
        worst["pressure"] = max(worst["pressure"],
                                residual(a+b-force.pressure, 1e-10, "path pressure"))
        gl, gr = kick*force.left, kick*force.right
        left.append((drift*a, drift*b, u.m*(2*dq[i]+dq[j])/6-gl))
        right.append((drift*a, drift*b, gr-u.m*(dq[i]+2*dq[j])/6))
        gravity.append((gl+gr, gl*vel[i]+gr*vel[j]))
        production.append(weight)
    info = dict(old=old, new=new, left=left, right=right, gravity=gravity,
                vel=vel, edges=edges, weights=production, worst=worst)
    for i in range(n):
        worst["traction"] = max(worst["traction"], residual(
            fsum(left[i])-fsum(right[i-1]), MECH, "unbalanced interior traction"))
        local = integrate(info, i, i+1)
        for key in ("momentum", "energy"):
            worst[key] = max(worst[key], abs(local[key]["residual"]))
    return info


def integrate(info, lo, hi):
    start = contents(info["old"], lo, hi)
    end = contents(info["new"], lo, hi)
    output = dict(production=fsum(info["weights"][lo:hi]))
    for d, key in enumerate(("momentum", "energy")):
        v0, v1 = ((info["vel"][lo], info["vel"][hi % len(info["old"])])
                  if d else (1., 1.))
        forces = dict(gravity=fsum(pair[d] for pair in info["gravity"][lo:hi]))
        for term, left, right in zip(TERMS[1:], info["left"][lo], info["right"][hi-1]):
            forces[term] = v0*left-v1*right
        delta = end[d]-start[d]
        error = delta-fsum(forces.values())
        residual(error, MECH, key+" control volume")
        output[key] = dict(forces, storage=delta, residual=error)
    return output


def moving(parts, start, end, sign):
    """Advance the opening labels, then reselect at the closing state."""
    require(sign in (-1, 1) and parts, "invalid side or empty interval")
    require(all(a["new"] == b["old"] for a, b in zip(parts, parts[1:])), "disconnected steps")
    first = contents(parts[0]["old"], *start)
    last = parts[-1]["new"]
    same, changed = contents(last, *start), contents(last, *end)
    native = [integrate(p, *start) for p in parts]
    result = dict(production=fsum(item["production"] for item in native),
                  labels=list(start), closing_labels=list(end))
    for d, key in enumerate(("momentum", "energy")):
        orient = 1 if d else sign
        terms = {t: orient*fsum(row[key][t] for row in native) for t in TERMS}
        terms["reindex"] = orient*(changed[d]-same[d])
        delta = orient*(changed[d]-first[d])
        error = delta-fsum(terms.values())
        residual(error, MECH, "reselected "+key)
        result[key] = dict(terms, storage=delta, residual=error)
    return result


def pooled(moments):
    """Combine fine steps in the same interval, allowing a different centre at each step."""
    require(moments and all(isfinite(m["amount"]) and m["amount"] >= 0 for m in moments),
            "invalid moment weights")
    live = [m for m in moments if m["amount"] > 0]
    if not live:
        return dict(amount=0., center=None, rms=None)
    require(all(isfinite(m[k]) and m[k] >= 0 for m in live for k in ("center", "rms")),
            "invalid spatial moments")
    total = fsum(m["amount"] for m in live)
    mean = fsum(m["amount"]*m["center"] for m in live)/total
    var = fsum(m["amount"]*(m["rms"]**2+(m["center"]-mean)**2) for m in live)/total
    return dict(amount=total, center=mean, rms=sqrt(var))
