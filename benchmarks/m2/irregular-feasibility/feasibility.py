"""Offline search for an explicit full-trace witness. No reconstruction policy."""

import numpy as np
from scipy.optimize import minimize
from scipy.sparse import csr_matrix, vstack

from joint import TOL
from m2c_reduce_localized_refinement import require


def block(height, width, row, col, values):
    return csr_matrix((values.ravel(), (row.ravel(), col.ravel())), shape=(height, width))


def paired_curl(ops):
    """C exchanges area_normal cross F with opposite signs at the two cells."""
    n, m = len(ops.v), len(ops.mass)
    col = 3*np.arange(m)[:, None] + [1, 2, 2, 0, 0, 1]
    exchange = ops.area_vector[:, [2, 1, 0, 2, 1, 0]] * [-1., 1., -1., 1., -1., 1.]

    def side(owner):
        row = 3*owner[:, None] + [0, 0, 1, 1, 2, 2]
        return block(3*n, 3*m, row, col, exchange/ops.v[owner, None])

    return side(ops.l) - side(ops.r)


def divergence(ops):
    """Stack the one-ring linear trace and the arithmetic flux divergence."""
    n = len(ops.v)

    def columns(index):
        return 3*index[:, None]+np.arange(3)

    def rows(index):
        return np.repeat(index[:, None], 3, axis=1)

    def point(sample):
        return block(n, 3*n, rows(ops.owner), columns(sample), ops.coefficient)

    def side(owner):
        values = 0.5*ops.area_vector/ops.v[owner, None]
        return sum(block(n, 3*n, rows(owner), columns(peer), values) for peer in (ops.l, ops.r))

    return vstack((point(ops.peer)-point(ops.first), side(ops.l)-side(ops.r)), format="csr")


class Problem:
    """Three normalized convex violations, in mass-scaled coordinates."""

    def __init__(self, ops, initial, target, limits):
        self.c, self.d = paired_curl(ops), divergence(ops)
        self.v = ops.v / ops.v.sum()
        self.target, self.initial = target, initial
        self.limits = np.asarray(limits, dtype=float)
        self.loss = float(np.average(np.linalg.norm(initial-target, axis=1), weights=self.v))
        require(self.loss > 0 and self.limits.shape == (2,) and np.all(self.limits > 0),
                "positive physical scales")
        self.factor = np.repeat(self.loss / np.cbrt(len(self.v)) / np.sqrt(ops.mass), 3)
        self.eps = 1.e-8 * self.loss

    def audit(self, ops):
        # Independent paired scatter and volume adjoints on deterministic probes.
        b = np.cos(np.arange(self.initial.size).reshape(-1, 3) + .25)
        f = np.sin(np.arange(self.factor.size).reshape(-1, 3) + .75)
        y = np.sin(np.arange(b.size).reshape(-1, 3) + .375)
        y[:, 2] = 0.
        ct = (self.c.T @ (ops.v[:, None]*b).ravel()).reshape(-1, 3) / ops.mass[:, None]
        dt = (self.d.T @ (ops.v*y[:, :2].T).ravel()).reshape(-1, 3) / ops.v[:, None]

        def scaled(x, z):
            return float(np.max(abs(x-z)) / max(1., np.max(abs(z))))

        gaps = dict(curl=scaled(self.c @ f.ravel(), ops.curl(f).ravel()),
                    curl_adjoint=scaled(ct, ops.curl_adjoint(b)),
                    divergence=scaled(self.d @ b.ravel(), ops.apply(b, np.zeros_like(y))[:, :2].T.ravel()),
                    volume_adjoint=scaled(dt, ops.adjoint(y, np.zeros_like(y))))
        require(max(gaps.values()) <= TOL, "sparse maps and volume adjoints")
        return gaps

    def objective(self, x):
        field = self.initial + (self.c @ (self.factor*x)).reshape(-1, 3)
        q = (self.d @ field.ravel()).reshape(2, -1)
        rms = np.sqrt((q*q) @ self.v)
        e = field - self.target
        lengths = np.sqrt(np.einsum("ij,ij->i", e, e) + self.eps**2)
        ratios = np.r_[rms/self.limits, (self.v @ lengths)/self.loss]
        violation = np.maximum(0., ratios - (1.-1.e-4))
        # The Euclidean transpose acts on the volume-weighted derivatives.
        mult = np.divide(violation[:2], self.limits*rms, out=np.zeros(2), where=rms > 0.)
        gradient = self.d.T @ (mult[:, None] * q * self.v).ravel()
        gradient += (violation[2]/self.loss) * ((self.v/lengths)[:, None]*e).ravel()
        return 0.5*float(violation @ violation), self.factor * (self.c.T @ gradient)

    def search(self):
        fit = minimize(self.objective, np.zeros_like(self.factor), method="L-BFGS-B", jac=True,
                       options=dict(maxiter=500, maxcor=12, maxls=40, ftol=1.e-15, gtol=1.e-10))
        require(np.isfinite(fit.x).all() and np.isfinite(fit.fun), "finite final iterate")
        stats = dict(iterations=int(fit.nit), evaluations=int(fit.nfev), objective=float(fit.fun),
                     reason=str(fit.message), status=int(fit.status))
        return (self.factor*fit.x).reshape(-1, 3), stats
