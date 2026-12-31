"""Continuum sensitivity at fixed spline radius. The decision still uses W = 1."""
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if not (HERE/"growth.py").is_file():
    sys.path.insert(0, str(HERE.parents[1]))
    sys.path.insert(0, str(HERE.parents[3]/"coupled-box"))
import growth
import softening


def integrate(guide, sound, eps, steps):
    weight, _ = softening.predicted(eps)
    h = math.log(growth.END/growth.START)/steps
    x = (1., 1., 1., 1.)
    for i in range(steps):
        def rate(fraction, state):
            t = math.log(growth.START)+h*(i+fraction)
            gas, _, dark, _ = state
            offset = 1.5*(weight-1.)*(.16*gas+.84*dark)
            u, g, v, d = growth.rhs(t, state, guide, sound)
            return u, g+offset, v, d+offset

        def shift(fraction, velocity):
            return tuple(y+h*fraction*v for y, v in zip(x, velocity, strict=True))
        a = rate(0., x)
        b = rate(.5, shift(.5, a))
        c = rate(.5, shift(.5, b))
        d = rate(1., shift(1., c))
        x = tuple(y+h*(s+2*t+2*u+v)/6 for y, s, t, u, v in zip(x, a, b, c, d, strict=True))
    return x


def reference(guide, eps):
    weight, cold = softening.predicted(eps)
    cold_row = integrate(0., 0., eps, 256)
    x, y = [integrate(guide, growth.SOUND, eps, steps) for steps in (256, 512)]
    peak = max(abs(a-b) for a, b in zip(x, y, strict=True))
    cold_error = max(abs(cold_row[i]-cold) for i in (0, 2))
    growth.require(max(peak, cold_error) <= 1.e-11, "continuum solver control")
    return dict(weight=weight, cold_error=cold_error, clock_error=peak, gas=y[0], dm=y[2])
