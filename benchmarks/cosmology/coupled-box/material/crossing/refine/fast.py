"""Vector form of material.field for a serial replay. The scalar oracle stays independent."""
import math

import numpy as np
import material as m


def kernel(d):
    """Use the scalar oracle's piecewise H and its first two integrals."""
    x = d-np.rint(d)
    r = np.abs(x)
    R = m.R
    h, slope = r.copy(), np.ones_like(x)
    first = r*r/2+3*R**2/80
    second = r*r*r/6+3*R**2*r/80-127*R**3/24192
    inside = r < R
    t = r[inside]/R
    value, derivative, integral, twice = (np.zeros_like(t) for _ in range(4))
    for shift, terms in m.POLY:
        # Positive part also handles the outer branch, which starts at degree six.
        u = np.maximum(0., t-shift)
        powers = [np.ones_like(u)]
        for _ in range(7):
            powers.append(powers[-1]*u)
        for k, c in terms:
            part = c*powers[k]
            value += part
            if k:
                derivative += k*c*powers[k-1]
            integral += part*u/(k+1)
            twice += part*u*u/((k+1)*(k+2))
    h[inside], slope[inside] = R*value, derivative
    first[inside], second[inside] = R**2*integral, R**3*twice
    c = 1/6+3*R**2/40
    sign = np.copysign(1., x)
    return (math.tau*(h-x*x-c), math.tau*(2*x-sign*slope),
            math.tau*sign*(first-r*r*r/3-c*r),
            math.tau*(second-r*r*r*r/12-c*x*x/2))


def field(x, mass, y, dust):
    """Rows are targets, columns are sources. Keep self terms and unsorted DM."""
    n = len(x)
    h = np.asarray(m.widths(x))
    m.require(min(h) > 0, "crossed gas faces")
    z = np.asarray(x+y)
    rho, points = np.asarray(mass)/h, np.asarray(dust)
    jumps = rho-np.roll(rho, 1)
    p, g, first, second = kernel(z[:, None]-z[None, :])
    phi = (first[:, :n]*jumps+p[:, n:]*points).sum(axis=1)
    primitive = (second[:n, :n]*jumps+first[:n, n:]*points).sum(axis=1)
    force = (-p[n:, :n]*jumps+g[n:, n:]*points).sum(axis=1)
    mean = (np.roll(primitive, -1)-primitive)/h
    edge = phi[:n]
    gas = np.column_stack((edge, mean, rho*(edge-mean), rho*(mean-np.roll(edge, -1))))
    dm = np.column_stack((phi[n:], points*force))
    m.require(np.isfinite(gas).all() and np.isfinite(dm).all(), "nonfinite vector field")
    return gas.tolist(), dm.tolist()
