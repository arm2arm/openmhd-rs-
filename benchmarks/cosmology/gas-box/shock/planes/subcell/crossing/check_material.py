"""Independent manufactured complete crossing, translation and fallback controls."""
from math import log
import sys

from controls import D, U, P, mixture
from material import Layer, budget, candidate, entropy, transfer
from piece import State, Split, TOL, check, reconstruct


def exact(f, boost=0.):
    """The pure endpoint limits have a known inactive state in this control only."""
    gas = mixture(f, boost)
    down, up = mixture(1., boost), mixture(0., boost)
    if f in (0., 1.):
        return Layer(gas, Split("split", f, down, up))
    return Layer(gas, reconstruct(down, gas, up))


def trajectory(boost=0.):
    peak, corrected, guarded = 0., 0, 0
    increments = []
    for j in range(128):
        a, b, c = [exact((j+h)/128, boost) for h in (0., .5, 1.)]
        before, after = budget(a), budget(c)
        actual, closure = transfer(a, c)
        work = candidate(a, b, c)
        check(work.raw is not None, "lost manufactured crossing")
        peak = max(peak, before["closure"], after["closure"], closure, work.closure,
                   abs(work.raw-P), abs(actual["ud"]["ds"]-log(D.entropy/U.entropy)),
                   abs(after["between"]-c.gas.k), abs(after["within"]),
                   abs(after["material"]-(j+1)/128*entropy(D)))
        if after["mixed"] < before["mixed"]:
            check(work.reason == "reversible", "late compression")
            guarded += 1
        else:
            check(work.accepted, "early compression")
            corrected += 1
        increments.append(work.raw)
    check(peak <= TOL and min(corrected, guarded) > 0, "complete trajectory")
    return increments, peak, corrected, guarded


def main(name):
    if name == "complete":
        _, peak, corrected, guarded = trajectory()
        print("PASS complete", peak, corrected, guarded)
    elif name == "translated":
        x = trajectory()
        for boost in (-3., 5.):
            y = trajectory(boost)
            check(x[2:] == y[2:] and max(abs(a-b) for a,b in zip(x[0], y[0])) <= TOL,
                  "boosted crossing")
        print("PASS translated", x[2:])
    elif name == "degenerate":
        a, b, c = exact(.25), exact(.5), exact(.75)
        check(candidate(Layer(U, reconstruct(U, U, U)), b, c).reason == "unsupported",
              "absent jump")
        check(candidate(c, b, a).reason == "expansion", "expansion")
        check(candidate(a, b, Layer(c.gas, a.split)).reason == "backward", "static fraction")
        reversed_jump = Layer(b.gas, Split("split", .5, U, D))
        check(candidate(a, reversed_jump, c).reason == "jump entropy", "entropy reversal")
        cold = State(D.V, D.e, D.u, 0.)
        check(not reconstruct(cold, cold, U).supported, "constant endpoint")
        print("PASS degenerate")
    else:
        raise ValueError(name)


if __name__ == "__main__":
    main(sys.argv[1])
