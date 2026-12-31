"""Manufactured tests of the jump, conservation, degeneracies and fine integration."""
import sys
from piece import State, GAMMA, TOL, check, observed, partition, reconstruct, trial

D = State(7/16, (57/20)*(7/16)/(GAMMA-1), 0.)
U = State(1., (3/5)/(GAMMA-1), 9/8)
P = (D.p+U.p)/2


def flux():
    def moving(s):
        w = s.u+7/8
        j = w/s.V
        return (j, s.p+j*w, j*(s.e+s.p*s.V+w*w/2))
    peak = max(abs(a-b) for a, b in zip(moving(D), moving(U)))
    check(peak <= TOL and D.entropy > U.entropy and moving(U)[0] == 2, "jump")
    check(abs(P*(U.V-D.V)-(D.e-U.e)) <= TOL, "energy secant")
    print("PASS flux", peak, "entropy ratio", D.entropy/U.entropy)


def mixture(f, boost=0.):
    return State(f*D.V+(1-f)*U.V, f*D.e+(1-f)*U.e,
                 (1-f)*U.u+boost, f*(1-f)*U.u**2/2)


def sharp():
    peak, corrected, reversible = 0., 0, 0
    for boost in (-3., 0., 5.):
        for f in (1/8, 1/4, 1/2, 3/4, 7/8):
            c = mixture(f, boost)
            sp = reconstruct(mixture(1., boost), c, mixture(0., boost))
            check(sp.supported, "missing split")
            peak = max(peak, abs(sp.f-f), abs(sp.used-c.k), sp.closure)
            for s, expected in ((sp.down, D), (sp.up, U)):
                peak = max(peak, abs(s.V-expected.V), abs(s.u-boost-expected.u),
                           abs(s.p-expected.p), abs(s.e-expected.e))
            a, b = mixture(f-1/64), mixture(f+1/64)
            work = (sp.down.p+sp.up.p)*(a.V-b.V)/2
            peak = max(peak, abs(work-(b.e-a.e)))
            pressure, reason = trial(sp, a.V, b.V, a.e)
            if pressure is None:
                check(reason == "reversible" and b.e*b.V**(GAMMA-1) < a.e*a.V**(GAMMA-1),
                      "misclassified exact path")
                reversible += 1
            else:
                check(abs(pressure-P) <= TOL, "accepted pressure")
                corrected += 1
    check(peak <= TOL and min(corrected, reversible) > 0, "sharp control")
    print("PASS sharp", peak, "accepted", corrected, "reversible fallback", reversible)


def fallback():
    c = mixture(.5)
    check(not reconstruct(D, D, D).supported and not reconstruct(U, c, D).supported,
          "uniform or expanding stencil")
    for k in (0., c.k/9, c.k*2):
        sp = reconstruct(D, State(c.V, c.e, c.u, k), U)
        check(sp.supported and abs(sp.used-min(k, c.k)) <= TOL, "energy cap")
        check(abs(sp.down.k-max(0., k-c.k)) <= TOL, "retained variance")
        check(trial(sp, .75, .76, .9) == (None, "no compression"), "expansion work")
    check(abs(observed(1., 1., -1., 1.).k-1/6) <= TOL, "linear field")
    print("PASS fallback")


def fractional():
    states = [State(1., 1., i) for i in range(4)]
    result = partition([.25]*4, states, .375)
    check(abs(result["down"]["mass"]-.375) <= TOL and
          abs(result["down"]["momentum"]-.125) <= TOL and
          abs(result["up"]["kinetic"]-1.6875) <= TOL and
          abs(result["all"]["variance"]-.625) <= TOL, "fractional integral")
    print("PASS fractional", result["closure"])


if __name__ == "__main__":
    {"flux": flux, "sharp": sharp, "fallback": fallback, "fractional": fractional}[sys.argv[1]]()
