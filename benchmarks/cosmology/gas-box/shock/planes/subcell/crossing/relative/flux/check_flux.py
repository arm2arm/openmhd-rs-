"""Manufactured controls with no archived states in the input."""
from dataclasses import replace
from math import log
import sys

from controls import D, U, P, mixture
from jump import fit
from piece import TOL, check
from solver import Edge, Patch, Volume, admissible, advance, edge_change, pressure, profile, riemann, traction


def path(boost):
    mass, dt = 1/64, 1/(8*64*16)
    initial = [mixture(float(i < 8), boost) for i in range(24)]
    model = Patch.initial(fit(initial), mass)
    left, right = Edge(boost, D.p), Edge(boost+U.u, U.p)
    peak, corrected, reversible = 0., 0, 0
    for step in range(1, 129):
        expected = 8+step/64
        old = model
        model, info = advance(old, left, right, dt)
        means, bins, residual = profile(model)
        entropy = info["entropy"]
        peak = max(peak, abs(model.location-expected), residual, info["closure"],
                   abs(info["swept"]-2*dt), abs(info["jump"]-(D.e-U.e)),
                   abs(entropy["up"]), abs(entropy["average_down"]),
                   abs(entropy["swept"]-log(D.entropy/U.entropy)),
                   abs(entropy["swept"]-entropy["predicted"]))
        for offset, state in enumerate(means):
            i = model.lo+offset
            g = min(1., max(0., expected-i))
            target = mixture(g, boost)
            peak = max(peak, *(abs(x-y) for x, y in zip(state.moments(), target.moments())),
                       abs(state.k-target.k))
            if g <= 0 or g > 1 or i < expected-1:
                continue
            start = mixture(g-1/64, boost)
            p, why, heat = pressure(old, model, info, i, start, target)
            peak = max(peak, abs(heat-target.e+start.e))
            if p is None:
                check(why == "reversible" and target.entropy < start.entropy, "reversal")
                reversible += 1
            else:
                peak = max(peak, abs(p-P))
                corrected += 1
    check(peak <= TOL and min(corrected, reversible) > 0 and corrected+reversible == 128,
          f"sharp path {peak} {corrected} {reversible}")
    return peak, corrected, reversible


def waves():
    out = []
    for speed in (.9, 1.4):
        wave = riemann(D, replace(U, u=speed))
        check((wave.star.p < D.p) == (speed < U.u) and wave.star.p > U.p, "branch")
        out.append((wave.j, wave.star.p, wave.peak))
    for action in (lambda: riemann(D, replace(U, u=-5.)), lambda: Edge(0., -1.).rates(0.),
                   lambda: Volume(1., 1., 2., 1.).state(), lambda: Volume(0., 1., 0., 1.).state()):
        try:
            action()
        except ValueError:
            continue
        raise ValueError("inadmissible")
    return out


def edges():
    peak = 0.
    m, dt, p = .125, .0078125, 1.4
    for boost in (-3., 0., 5.):
        a, b = .35+boost, 1.05+boost
        da, db = -.08, .03
        l, r = traction(p, m, dt, da, db)
        change = edge_change(Edge(a+da/2, l), Edge(b+db/2, r), dt)
        dv = (a-b+(da-db)/2)*dt
        kinetic = lambda x, y: m*(x*x+x*y+y*y)/6
        energy = kinetic(a+da, b+db)-kinetic(a, b)-p*dv
        reverse = edge_change(Edge(-b-db/2, r), Edge(-a-da/2, l), dt)
        for actual, expected, sign, rev in zip(change, (0., dv, m*(da+db)/2, energy),
                                               (1, 1, -1, 1), reverse):
            peak = max(peak, abs(actual-expected), abs(sign*actual-rev))
    check(peak <= TOL, "boundary balance")
    return peak


def limiter():
    a, b = U, replace(U, e=U.e+.1)
    check(admissible(a, b, [(.7, D), (.3, U)]), "closer")
    check(not admissible(b, a, [(.7, D), (.3, U)]), "reversed")
    check(not admissible(a, b, [(.3, D), (.7, U)]), "majority upstream")
    check(admissible(a, a, [(1., D)]), "tie")
    hot = replace(a, V=2., e=b.e)
    check(not admissible(a, b, [(1., hot)]), "pressure cost")
    dense = replace(a, V=.5)
    check(not admissible(a, b, [(1., dense)]), "heat cost")
    return 6


def translation():
    a, b = path(-3.), path(5.)
    check(a[1:] == b[1:], "translated decisions")
    return a, b


if __name__ == "__main__":
    tag = sys.argv[1]
    result = dict(sharp=lambda: path(0.), translation=translation, riemann=waves,
                  edges=edges, limiter=limiter)[tag]()
    print("PASS", tag, result)
