"""One independent W2/W4 wall reference per REANA workflow.

Read the binary64 inputs exactly. Integrate the isentrope using symmetric
power-series quadrature. For compression eliminate pressure with momentum
conservation and solve the energy jump, without the W5 shock formula.
"""

from decimal import Decimal as D, localcontext
import json
from pathlib import Path
import sys


def integral(t, g, b):
    """Integral of 3 sqrt(g + b u) from t to 1 after q = u³ in W2."""
    value = D(0)
    while t < 1:
        end = min(D(1), 2*t + g/b) if b else D(1)
        mid = (t + end)/2
        radius = (end - t)/2
        baseline = g + b*mid
        ratio2 = (radius*b/baseline)**2
        # The affine argument at most doubles on one panel. |ratio| <= 1/3.
        # Integrate even terms exactly. Omitted absolute sum <= 9/8 next term.
        total = term = D(1)
        for k in range(0, 400, 2):
            term *= ratio2*(2*k-1)*(2*k+1)/(4*(k+1)*(k+2))
            correction = term/(k+3)
            total += correction
            if abs(correction) < D("1e-97"):
                break
        else:
            raise ArithmeticError("quadrature did not converge")
        value += 6*radius*baseline.sqrt()*total
        t = end
    return value


def root(lo, hi, residual):
    if not residual(lo) > 0 > residual(hi):
        raise ArithmeticError("missing reference bracket")
    for _ in range(320):
        mid = (lo+hi)/2
        if residual(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo+hi)/2


def reference(row):
    def vector(key):
        return [D.from_float(float.fromhex(v)) for v in row[key]]

    n, v, w, field = map(vector, ["normal", "velocity", "wall", "field"])
    if sum(x*x for x in n) != 1 or sum(x*y for x,y in zip(n,field)) != 0:
        raise ValueError("invalid input frame")
    a = sum((x-y)*z for x,y,z in zip(v,w,n))
    b = sum(x*x for x in field)
    g = D(5)/3
    m = b/2
    p0 = 1+m
    vacuum = integral(D(0),g,b)
    delta = a + vacuum
    out = dict(a=a, vacuum=vacuum, threshold_distance=delta)
    # The symbolic threshold maps to either side when rounded and boosted.
    # This classification is confined to the registered threshold fixtures.
    if row["branch"] == "threshold":
        if abs(delta) > D("1e-14")*(g+b).sqrt():
            raise ArithmeticError("threshold input mismatch")
        return dict(out,branch="threshold")
    if delta < 0:
        return dict(out,branch="vacuum")
    if a == 0:
        branch, rho, p = "contact", D(1), D(1)
    elif a < 0:
        branch = "fan"
        t = root(D(0),D(1),lambda u: a+integral(u,g,b))
        rho, p = t**3, t**5
    else:
        branch = "shock"

        def jump(r):
            # W4 times r (r-1). The factor removes the pole at r=1.
            h = r-1
            total_times_h = h*p0 + r*a*a
            thermal_times_h = total_times_h - h*m*r*r
            return (3*thermal_times_h/2 + h*m*r*r
                    - h*r*(D("1.5")+m) - h*(total_times_h+h*p0)/2)

        rho = root(D(1),D(4),jump)
        p = p0 + rho*a*a/(rho-1) - m*rho**2
    if not (rho > 0 and p > 0):
        raise ArithmeticError("inadmissible reference state")
    return dict(out,branch=branch,rho=rho,p=p,traction=p+m*rho**2)


def solve(row):
    with localcontext() as ctx:
        ctx.prec = 115
        first = reference(row)
        ctx.prec = 145
        second = reference(row)
        for k,v in second.items():
            if k == "branch":
                if first[k] != v or v != row[k]:
                    raise ArithmeticError("wrong branch")
            elif abs(v-first[k]) > D("1e-85"):
                raise ArithmeticError("insufficient oracle precision")
        return {k:str(v) for k,v in second.items()}


if __name__ == "__main__":
    path = Path(__file__).with_name("incidents.jsonl")
    cases = [json.loads(line) for line in path.read_text(encoding="ascii").splitlines()]
    case, = (r for r in cases if r["case"] == sys.argv[1])
    print(json.dumps({"case":case["case"], **solve(case)},sort_keys=True))
