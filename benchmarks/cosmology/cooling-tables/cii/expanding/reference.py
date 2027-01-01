"""High-precision expanding thermal comparison, one REANA job per trajectory."""
from decimal import Decimal as D
import json
import sys

from measure import MP, PI, population, require

H = D("0.678")
MASS = D("1.3271244e30") / D("6.67430e-11") / H
LENGTH = D("3.085677581491367e22") / H
WIDTH = D("0.005")
H0 = 100000 / LENGTH
OMEGA = D("0.3")
Z = D("0.002")
RHO = D("0.16") * (3 * OMEGA * 100**2) / (8 * PI * D("43.0187083681447"))
RHO0 = RHO * MASS / LENGTH**3


def track(label, count):
    """RK4 in scale factor. Q is energy radiated minus absorbed per kg."""
    z, initial = {"cool": (D(12), D(400)), "heat": (D(48), D(110))}[label]
    require(count in (128, 256), "reference count")
    a0 = 1 / (1 + z)
    cv, _ = population(RHO0 / a0**3, z, Z)

    def slope(a, u):
        rho = RHO0 / a**3
        h = H0 * (OMEGA / a**3 + 1 - OMEGA).sqrt()
        local_cv, solve = population(rho, 1 / a - 1, Z)
        require(abs(local_cv / cv - 1) <= D("1e-70"), "composition")
        loss = solve(u / cv)[4] / (rho * a * h)
        return -2 * u / a - loss, loss, 1 / (a * h)

    y = (cv * initial, D(0), D(0))
    da = a0 * D("0.02") / count
    for i in range(count):
        a = a0 + i * da
        first = slope(a, y[0])
        second = slope(a + da / 2, y[0] + da * first[0] / 2)
        third = slope(a + da / 2, y[0] + da * second[0] / 2)
        fourth = slope(a + da, y[0] + da * third[0])
        y = tuple(v + da * (p + 2*q + 2*r + s) / 6
                  for v, p, q, r, s in zip(y, first, second, third, fourth))
    end = a0 + count * da
    result = dict(a0=a0, u0=initial * cv, a=end, u=y[0], temperature=y[0] / cv,
                  transfer=y[1], seconds=y[2], density=RHO0 / end**3)
    return dict(case=label, steps=count, **{key: str(v) for key, v in result.items()})


if __name__ == "__main__":
    print(json.dumps(track(sys.argv[1], int(sys.argv[2])), indent=2, sort_keys=True))
