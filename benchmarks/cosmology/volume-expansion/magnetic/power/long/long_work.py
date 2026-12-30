"""Measure signed long work from archived TreePM kick boundaries."""

import json
from math import floor, fsum, sqrt
from pathlib import Path
import sys

from planar import N, Body, Operator, cuts, displacement, energy, integrate, move, slope

PARENT = Path(__file__).resolve().parents[1]
if (PARENT/"power.py").is_file():
    sys.path[:0] = [str(PARENT), str(PARENT/"short")]
from power import near, parse, require
from probe import fixed, read


def bodies(gas, dm):
    return [Body(x["x"], x["mass"], x.get("width") or 0.) for x in gas+dm]


def derivative(op, state, q):
    v = [Body(x, 0.) for x in q]
    samples = {}
    for h in (2e-6, 1e-6):
        for t in (-h, h):
            path = move(state, v, t)
            require(all(floor(N*a.x) == floor(N*b.x) for a,b in
                        zip(state[op.n:], path[op.n:])), "point crossed knot")
            samples[t] = {k:energy(path, f) for k,f in op.solve(path).items()}
    def centered(k, h):
        return (samples[h][k]-samples[-h][k])/(2*h)
    return {k:2*centered(k, 1e-6)-centered(k, 2e-6) for k in samples[1e-6]}


def boundary(op, e, delta, drift, native):
    state = bodies(e["gas"], e["dm"])
    q = [x["mid"] for x in e["gas"]+e["dm"]]
    numeric = derivative(op, state, q)
    out = {}
    for key, f in op.solve(state).items():
        u = energy(state, f)
        archived = native[key]
        near(u, archived["u"], "long binding")
        terms = list(zip(state, q, f))
        def power(field, group):
            return fsum(b.mass*v*getattr(s, field) for b,v,s in group)
        gas = power("spectral", terms[:op.n])
        dm = power("spectral", terms[op.n:])
        near(e["k"]*gas, archived["gas"], "gas kick")
        near(e["k"]*dm, archived["dm"], "point kick")
        bind = power("binding", terms)
        near(bind, -numeric[key], "rigid derivative", 1e-11)
        net = {name:fsum(b.mass*getattr(s, name) for b,_,s in terms)
               for name in ("spectral", "binding")}
        near(net["spectral"], 0., "recoil", 2e-11)
        mass = fsum(b.mass for b,_,_ in terms)
        def rms(fn):
            return sqrt(fsum(b.mass*fn(s)**2 for b,_,s in terms)/mass)
        rate = {k:v/drift for k,v in slope(op.n, state, f, delta).items()}
        out[key] = dict(u=u, du=u-archived["u"], spectral=gas+dm, binding=bind,
                        rigid_fd=numeric[key], fd_error=bind+numeric[key],
                        spectral_minus_binding=gas+dm-bind, net=net,
                        spectral_rms=rms(lambda s:s.spectral),
                        delta_rms=rms(lambda s:s.spectral-s.binding),
                        chord_rate=rate, chord_plus_power=fsum(rate.values())+gas+dm,
                        gas_kick_error=e["k"]*gas-archived["gas"],
                        dm_kick_error=e["k"]*dm-archived["dm"])
    # Both original long-only gathers on these gas states against the
    # two initial point sets were saved externally by the native probe.
    fixed_errors = {}
    for d in (3,15):
        frozen = bodies(e["gas"], fixed(d))
        f = op.solve(frozen)["lx"]
        error = max(abs(s.spectral-g["lx"+str(d)]) for g,s in zip(e["gas"], f))
        near(error, 0., "frozen force", 1e-11)
        near(energy(frozen, f), e["fixed"][d], "frozen binding")
        fixed_errors[d] = error
    out["fixed_error"] = fixed_errors
    return out


def partition(key, ends, bounds, scale, drift, coarse, fine, archived):
    left, right = [e[key] for e in bounds]
    du = right["u"]-left["u"]
    error = fsum(fine.values())-du
    change = max(abs(x-coarse[k]) for k,x in fine.items())
    near(change, 0., "chord refinement")
    near(error, 0., "binding partition")
    def work(field):
        return fsum(e["k"]*r[key][field] for e,r in zip(ends, bounds))
    translation = fine["gas"]+fine["dm"]
    endpoint = .5*drift*fsum(r[key]["chord_rate"][k] for r in bounds for k in ("gas","dm"))
    terms = dict(gather=work("spectral_minus_binding"),
                 kinematics=work("binding")+scale*endpoint,
                 gradient=scale*(translation-endpoint),
                 mass=scale*fine["mass"], width=scale*fine["width"])
    residual = fsum(terms.values())
    near(residual, archived["defect"], "signed balance")
    return dict(terms=terms, translation={k:scale*fine[k] for k in ("gas","dm")},
                spectral_work=work("spectral"), rigid_work=work("binding"),
                binding_change=scale*du, defect=archived["defect"],
                closure=residual-archived["defect"], chord_error=error, refinement=change)


def reduce_case(raw, n, d, previous):
    header, ends, parts, scale, step, _ = read(raw, n, d, previous)
    native = [r for label,r in parse(raw) if label == "PART"]
    states = [bodies(e["gas"], e["dm"]) for e in ends]
    delta = [displacement(a,b) for a,b in zip(*states)]
    require(all(v.mass == 0 for v in delta[n:]), "point inventory")
    op = Operator(n)
    drift = step["drift"]
    bounds = [boundary(op, e, delta, drift, {r["key"]:r for r in native[i:i+6]})
              for i,e in zip((0,6), ends)]
    knots = cuts(states[0], delta)
    coarse, fine = [integrate(op, states[0], delta, knots, p) for p in (4,8)]
    totals = {k:partition(k, ends, bounds, scale, drift, coarse[k], fine[k], parts[k])
              for k in ("lg","lx")}
    return dict(header=header, bounds=bounds, intervals=len(knots)-1, evaluations=op.calls,
                scale=scale, drift=drift, totals=totals)


if __name__ == "__main__":
    n,d = map(int, sys.argv[1:])
    old = Path("previous.txt").read_text() if d == 3 else None
    data = reduce_case(Path("trace.txt").read_text(), n, d, old)
    print(json.dumps(data, sort_keys=True, indent=2, allow_nan=False))
