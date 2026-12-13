"""Registered spline sensitivity cases and independent pressureless estimate."""
from fractions import Fraction
import json
import math
from pathlib import Path
import sys

BASE = {
    'eps-default': ('offset', 8, 32, 8, 0),
    'eps16-n16': ('mode', 16, 128, 8, 0, '--softening', 1/16),
}
EXTRA = {
    **{f'eps{den}-n{n}': ('mode', n, 128, 8, 0, '--softening', 1/den)
       for n in (16, 32) for den in (16, 32, 64) if (den, n) != (16, 16)},
    'eps32-n32-half': ('mode', 32, 128, 16, 0, '--softening', 1/32),
}
RESTARTS = {*BASE, 'eps32-n16'}


def moment(order):
    """Integral of x**order dM, with the spline split at x = 1/2."""
    low = (32, 0, -192, 192)
    high = (64, -192, 192, -64)
    total = Fraction()
    for i, (a, b) in enumerate(zip(low, high)):
        j = order + 3 + i
        total += (b + (a-b)*Fraction(1, 2)**j)/j
    return total


def predicted(eps):
    """Continuum EdS growth in the cold limit at a/a0 = 5/4."""
    if eps not in (0., 1/16, 1/32, 1/64):
        raise ValueError('unregistered spline scale')
    kr = math.tau * 2.8 * eps
    # For kr <= 1.1 the first omitted sinc term is below 1.4e-19.
    w = math.fsum(float(moment(2*j))*(-kr*kr)**j/math.factorial(2*j+1) for j in range(10))
    p = (math.sqrt(1+24*w)-1)/4
    m = -0.5-p
    growth = ((1-m)*1.25**p + (p-1)*1.25**m)/(p-m)
    return w, growth


if __name__ == '__main__':
    if sys.argv[1:] == ['--predict']:
        for eps in (0., 1/16, 1/32, 1/64):
            w, value = predicted(eps)
            print(f'eps={eps:g}  W={w:.10f}  growth={value:.10f}  shift={100*(value/1.25-1):.6f}%')
    else:
        from case import CASES, RESTART, run, sha
        spec = json.loads(Path('case.json').read_bytes())
        if spec['softening'] != sha(Path(__file__).read_bytes()) or spec['case'] not in {**BASE, **EXTRA}:
            raise ValueError('unknown softening comparison')
        CASES.update({**BASE, **EXTRA})
        RESTART.update(RESTARTS)
        run()
