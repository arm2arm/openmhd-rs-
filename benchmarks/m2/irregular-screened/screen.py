"""One screened Stokes correction from the field and the current mesh alone."""

import numpy as np
from scipy.optimize import minimize

from feasibility import divergence, paired_curl
from m2c_reduce_localized_refinement import require
from nonlinear import Limited


OPTIONS = dict(maxiter=64, maxcor=12, maxls=40, ftol=1.e-15, gtol=1.e-10)


def delivered(ops, initial, trace):
    require(trace.shape == ops.mass.shape and np.isfinite(trace).all(), "one finite scalar per face")
    potential = np.zeros_like(ops.area_vector)
    potential[:, 2] = trace
    field = initial + ops.curl(potential)
    require(np.isfinite(field).all() and np.array_equal(initial[:, 2], field[:, 2]), "axial scatter")
    return field


class Screen:
    def __init__(self, ops, initial, background):
        mean = np.asarray(background)
        require(initial.shape == (len(ops.v), 3) and mean.shape == (3,)
                and np.isfinite(initial).all() and np.isfinite(mean).all()
                and np.all(initial[:, 2] == mean[2]), "finite axial field")
        self.ops, self.initial = ops, initial
        volume = ops.v.sum()
        self.v = ops.v / volume
        self.s2 = float(self.v @ np.sum((initial-mean)**2, axis=1))
        require(np.isfinite(self.s2), "finite field scale")
        self.constant = bool(np.all(initial == initial[0]))
        if self.constant:
            return
        require(self.s2 > 0., "positive fluctuation scale")
        self.ell2 = (np.cbrt(volume)/(2*np.pi))**2
        h = np.cbrt(volume/len(ops.v))
        self.factor = h * np.sqrt(self.s2/(ops.mass/volume))
        self.c = paired_curl(ops)[:, 2::3]
        self.d = divergence(ops)

    def evaluate(self, x):
        increment = (self.c @ (self.factor*x)).reshape(-1, 3)
        field = self.initial + increment
        q = (self.d @ field.ravel()).reshape(2, -1)
        limited = Limited(self.ops, field)
        residual = self.v @ (np.sum(q*q, axis=0) + limited.value**2)
        loss = self.v @ np.sum(increment**2, axis=1)
        energy = (loss + self.ell2*residual)/(2*self.s2)
        # Limited.adjoint is a volume adjoint. The two sparse matrices
        # instead have ordinary Euclidean transposes.
        weighted = self.v[:, None]*(increment + self.ell2*limited.adjoint(limited.value))
        dual = weighted.ravel() + self.ell2*(self.d.T @ (q*self.v).ravel())
        derivative = self.factor*(self.c.T @ dual)/self.s2
        require(np.isfinite(energy) and np.isfinite(derivative).all(), "finite screened objective")
        return float(energy), derivative

    def solve(self):
        zero = np.zeros_like(self.ops.mass)
        if self.constant:
            return zero, dict(reason="constant", iterations=0, evaluations=0)
        start, _ = self.evaluate(zero)
        fit = minimize(self.evaluate, zero, method="L-BFGS-B", jac=True, options=OPTIONS)
        require(np.isfinite(fit.x).all() and 0 <= fit.fun <= start, "finite, nonincreasing energy")
        trace = self.factor*fit.x
        return trace, dict(initial=start, final=float(fit.fun), iterations=int(fit.nit),
                           evaluations=int(fit.nfev), status=int(fit.status), reason=str(fit.message),
                           gradient_max=float(np.max(abs(fit.jac))))
