"""Independently advance the five gas integrals on each signed W40 interval."""
import math

import numpy as np

from advective import error
from direct import materialize, step
from donor import accumulate, dot
from face_fan import fan, times
from physical_flux import traces
from replay import require
from scalar import GAMMA, FIELD, POTENTIAL, PHI

GAS_LIMIT = 5.e-14
GCL_LIMIT = 1.e-12
BALANCE = 2.e-12


def conserved(side, normal):
    velocity = side.vt+times(side.vn, normal)
    return np.column_stack((side.rho, times(side.rho, velocity), side.energy))


def branch(normal, bn, side, select):
    q, total, speed, star, inner, central = side
    gas = conserved(q, normal)
    magnetic = q.bt+times(bn, normal)
    work = total*q.vn-bn*(bn*q.vn+dot(q.vt, q.bt))
    rest = times(q.vn, gas)
    rest[:, 1:4] += times(total, normal)-times(bn, magnetic)
    rest[:, 4] += work
    outer = conserved(star, normal)
    flux = rest+times(speed, outer-gas)+times(select(inner, 0.), conserved(central, normal)-outer)
    return gas, rest, flux


def restore(rest, velocity):
    """Transform momentum and total energy from a face moving with velocity w."""
    gas = rest.copy()
    gas[:, 1:4] += times(rest[:, 0], velocity)
    gas[:, 4] += dot(rest[:, 1:4], velocity)+.5*rest[:, 0]*dot(velocity, velocity)
    return gas


def solve(left, right, normal, velocity, omega):
    bn, middle, l, r = fan(left, right, normal, velocity, omega)
    u, f, a = branch(normal, bn, l, np.minimum)
    v, g, b = branch(normal, bn, r, np.maximum)
    sl, sr = l[2], r[2]
    hll = (times(sr, f)-times(sl, g)+times(sl*sr, v-u))/(sr-sl)[:, None]
    hlld = np.where((middle >= 0.)[:, None], a, b)
    return restore(hll+times(omega, hlld-hll), velocity), restore(hll, velocity)


def stage(faces, volume, state):
    a, b, weight = traces(faces, volume, state)
    flux, hll = solve(a, b, faces.normal, faces.velocity, weight)
    return faces, state[:, :5]/volume[:, None], times(faces.area, flux), times(faces.area, hll)


def incidence(i, j, x, n):
    return accumulate(i, x, n)-accumulate(j, x, n)


def adjust(i, j, weight, defect, scale):
    """Solve on all owners using a rank-one gauge instead of grounding one cell."""
    n = len(defect)
    require(np.all(np.isfinite(weight)) and np.all(weight > 0) and np.all(i != j)
            and np.all(scale > 0) and np.isfinite(defect).all(), "volume inputs")
    a = np.zeros((n, n))
    np.add.at(a, (i, j), -weight)
    np.add.at(a, (j, i), -weight)
    np.fill_diagonal(a, -a.sum(axis=1))
    # A periodic constant is the sole supported null mode.
    require(abs(math.fsum(defect)) <= 128.*np.finfo(float).eps*math.fsum(scale), "volume sum")
    x = np.linalg.solve(a+a.trace()/(n*n), defect)
    change = weight*(x[i]-x[j])
    residual = error((incidence(i, j, change, n)-defect)/scale, "geometric conservation", GCL_LIMIT)
    return change, residual


def sweep(dt, old, volume, end, stages):
    """Scatter the two opposite contributions of every oriented edge, even parallel ones."""
    n = len(volume)
    require(len(stages) in (1, 2) and np.all(volume > 0) and np.all(end > 0)
            and np.isfinite(end).all() and dt > 0 and math.isfinite(dt), "sweep parameters")
    h = dt/len(stages)
    i = np.concatenate([f.left for f, *_ in stages])
    j = np.concatenate([f.right for f, *_ in stages])
    weight = np.concatenate([f.area for f, *_ in stages])/len(stages)
    defect = end-volume-h*sum(f.volume_rate for f, *_ in stages)
    change, closure = adjust(i, j, weight, defect, np.maximum(volume, end))
    density = sum(q for _, q, *_ in stages)/len(stages)
    correction = times(change, .5*(density[i]+density[j]))
    physical = h*np.vstack([flux for _, _, flux, _ in stages])
    diff = physical-h*np.vstack([hll for _, _, _, hll in stages])
    delta = incidence(i, j, correction-physical, n)
    result = old+delta
    imbalance = error(delta.sum(axis=0), "periodic gas balance", BALANCE)
    return result, dict(closure=closure, imbalance=imbalance), (
        result-incidence(i, j, correction, n), result+incidence(i, j, diff, n))


def validate(volume, gas, field):
    require(gas.shape == (len(volume), 5) and np.all(gas[:, 0] > 0) and np.all(volume > 0)
            and np.isfinite(gas).all(), "positive mass")
    internal = gas[:, 4]-.5*(dot(gas[:, 1:4], gas[:, 1:4])/gas[:, 0]+volume*dot(field, field))
    pressure = (GAMMA-1.)*internal/volume
    require(np.isfinite(pressure).all() and np.all(pressure > 0), "positive gas pressure")


def coupled(dt, before, after, reference):
    mesh, _, data, _ = before
    terminal, _, _ = after
    v, end = mesh.curl.volume, terminal.curl.volume
    old = data[:, :5]
    start = materialize(mesh.curl, old, data[:, POTENTIAL], data[:, PHI])
    first = stage(mesh.faces, v, start)
    forecast = sweep(dt, old, v, end, [first])
    magnetic = step(dt, before, after, forecast[0], reference)
    star = np.column_stack((forecast[0], *magnetic[1]))
    second = stage(terminal.faces, end, star)
    corrected = sweep(dt, old, v, end, [first, second])
    validate(end, corrected[0], magnetic[2][2])
    return magnetic, (forecast, corrected)


def compare_gas(volume, computed, recorded):
    gas, checks, (raw, hll) = computed
    validate(volume, recorded[:, :5], recorded[:, FIELD])
    target = recorded[:, :5]
    return dict(**checks, errors=[error(d, "gas", GAS_LIMIT) for d in (gas-target).T],
                omit_sweep=error(raw-target, "raw", math.inf), hll=error(hll-target, "HLL", math.inf))
