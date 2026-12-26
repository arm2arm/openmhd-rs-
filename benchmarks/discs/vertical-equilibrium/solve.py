#!/usr/bin/env python3
"""Independent equilibrium calculation for Rendon Restrepo et al. (2025), Fig. 4."""
import math
import sys

import numpy as np
from scipy.integrate import solve_ivp
from scipy.special import erf

C = math.sqrt(math.pi / 2)
PAIRS = np.array([[.05, .05], [50., .05], [50., 50.], [.05, 50.], [1., 1.]])
RATIOS = (1, 10, 100)
# "comparison" tests the separate normalization in COMPARISON.md.
COMPARISON = False
NQ = 101
NZ = 50000


def theta(s):
    return np.expm1(-0.5 * s*s) + C * s * erf(s / math.sqrt(2))


def parameters(pairs):
    gas, dust = ((.5 if COMPARISON else C) / pairs).T
    return gas, dust, 1 / np.sqrt(1 + gas + dust)


def approx(s, gas, dust, k, xi):
    """Log density at s = z / H_g^sg, using the rescaling in Appendix E."""
    factor = 4/math.pi if COMPARISON else 1.
    return -k*k * (0.5*s*s + factor*gas*theta(s) + factor*dust*theta(xi*s) / xi**2)


def solve(xi, gas, dust, k, end, star=1.):
    """Integrate all columns of one strip in the rescaled height coordinate."""
    n = len(gas)
    ga, da = (4 / math.pi) * gas, (4 / math.pi) * dust

    def rhs(_, state):
        u = state[:n]
        return np.concatenate((state[n:], -k*k * (star + ga*np.exp(u) + da*np.exp(xi*xi*u))))

    result = solve_ivp(rhs, (0., end), np.zeros(2*n), method="DOP853", dense_output=True,
                       rtol=2e-12, atol=1e-14)
    if not result.success:
        raise ArithmeticError(result.message)
    return lambda s: result.sol(s)[:n]


def heights(xi):
    return np.r_[0., np.geomspace(.01 / xi, 5., NZ)]


def maps(pairs, xi):
    gas, dust, k = parameters(pairs)
    s = heights(xi)
    # The forward solution is in log density. expm1 avoids subtractive cancellation.
    solution = solve(xi, gas, dust, k, s[-1])
    sums = np.zeros(len(k))
    for j in range(0, len(s), 2048):
        x = s[j:j+2048]
        model = approx(x, gas[:, None], dust[:, None], k[:, None], xi)
        sums += np.sum(np.expm1(model - solution(x))**2, axis=1)
    return np.log10(np.sqrt(sums) / len(s))


def profiles(xi):
    x = np.geomspace(.01, 10., 301)
    gas, dust, k = parameters(PAIRS)
    rows = []
    for g, d, scale in zip(gas, dust, k):
        s = x / scale
        ref = solve(xi, np.array([g]), np.array([d]), np.array([scale]), s[-1])(s)[0]
        rows.extend([np.exp(ref), np.exp(approx(s, g, d, scale, xi))])
    return np.column_stack([x, *rows])


def independent(qg, qd, xi, x, s):
    """Scalar RK45 in z/H_g, using Eq. 19 and explicit midplane densities."""
    if COMPARISON:
        qg, qd = qg*math.sqrt(2*math.pi), qd*math.sqrt(2*math.pi)
    rg, rd = C / (math.pi**2 * qg), C / (math.pi**2 * qd)
    k = (1 + math.pi**2 * (rg + rd))**-0.5

    def rhs(_, v):
        return v[1], -1 - 4*math.pi*(rg*math.exp(v[0]) + rd*math.exp(xi**2*v[0]))

    out = solve_ivp(rhs, (0., max(x[-1], k*s[-1])), [0., 0.], dense_output=True,
                    method="RK45", rtol=4e-13, atol=1e-15)
    if not out.success:
        raise ArithmeticError(out.message)
    # Evaluate Eq. 22 directly in terms of physical height and the two Q^sg.
    z = k * s
    hg, hd = k, k / xi
    if COMPARISON:
        model = -z**2/2 - 4*math.pi*(rg*hg**2*theta(z/hg) + rd*hd**2*theta(z/hd))
    else:
        model = -z**2 / 2 - C * (theta(z/hg)/(qg/k**2) + theta(z/hd)/(xi**2*qd/k**2))
    dev = np.exp(model) / np.exp(out.sol(z)[0]) - 1
    return np.exp(out.sol(x)[0]), math.log10(np.linalg.norm(dev) / s.size)


def preflight():
    s = np.linspace(0, 5, 151)
    zero, one = np.zeros(1), np.ones(1)
    gaussian = solve(1, zero, zero, one, 5)(s)[0]
    sheet = solve(1, one * math.pi/2, zero, one, 5, star=0.)(s)[0]
    symmetry = maps(PAIRS, 1)
    errors = [np.max(abs(np.exp(gaussian)-np.exp(-.5*s**2))),
              np.max(abs(np.exp(sheet)-np.cosh(s)**-2)), abs(symmetry[1]-symmetry[3])]
    print("LIMITS", *(f"{v:.12g}" for v in errors))
    if not max(errors) < 1e-8:
        raise ArithmeticError("failed analytic limits or exchange symmetry")
    for xi in RATIOS:
        curves, scores, s = profiles(xi), maps(PAIRS, xi), heights(xi)
        for i, (qg, qd) in enumerate(PAIRS):
            density, norm = independent(qg, qd, xi, curves[:, 0], s)
            diff = np.max(abs(density-curves[:, 1+2*i]))
            delta = abs(norm - scores[i])
            print(f"CHECK {xi} {qg:g} {qd:g} {diff:.10g} {delta:.10g} {norm:.12g}")
            if not (diff < 1e-8 and delta < 1e-5):
                raise ArithmeticError("independent solution differs")
    print("COMPLETE preflight")


def run(xi):
    if xi not in RATIOS:
        raise ValueError("invalid effective speed ratio")
    print("PROFILE x " + " ".join(f"numeric{j} model{j}" for j in range(5)))
    np.savetxt(sys.stdout, profiles(xi), fmt="%.12e")
    print("MAP rows=Qd columns=Qg log10_error")
    q = np.geomspace(.01, 100., NQ)
    for d in q:
        values = maps(np.column_stack([q, np.full_like(q, d)]), xi)
        if not np.all(np.isfinite(values)):
            raise ArithmeticError("nonfinite error map")
        print(" ".join(f"{x:.12e}" for x in values), flush=True)
    print("COMPLETE", xi)


if __name__ == "__main__":
    np.seterr(invalid="raise", divide="raise", over="raise", under="ignore")
    if len(sys.argv) != 3 or sys.argv[2] not in ("printed", "comparison"):
        raise SystemExit("use solve.py preflight|1|10|100 printed|comparison")
    COMPARISON = sys.argv[2] == "comparison"
    if sys.argv[1] == "preflight":
        preflight()
    else:
        run(int(sys.argv[1]))
