"""Necessary error from volume adjoints. Only dual witnesses are optimized."""

import math

import numpy as np
from scipy.optimize import minimize
from scipy.sparse import vstack


class Bound:
    def __init__(self, maps, volume, target, caps):
        self.v = volume
        self.sqrt_v = np.sqrt(volume)
        self.d = vstack(maps, format="csr")
        self.caps = np.asarray(caps)
        self.t = target.ravel()
        self.q = (self.d @ self.t).reshape(-1, len(volume))
        self.p = 2*math.log2(len(volume))

    def transpose(self, z):
        """Map physical witnesses to one V-weighted adjoint vector per cell."""
        raw = self.d.T @ (self.v * z).ravel()
        return raw.reshape(-1, 3) / self.v[:, None]

    def certificate(self, z):
        w = self.transpose(z)
        maximum = float(np.max(np.linalg.norm(w, axis=1)))
        lhs = math.fsum((self.v * z * self.q).ravel())
        rhs = math.fsum((self.v[:, None] * w * self.t.reshape(-1, 3)).ravel())
        gap = abs(lhs - rhs) / max(1., abs(lhs), abs(rhs))
        penalty = math.fsum(b * math.sqrt(math.fsum(self.v*x*x)) for b, x in zip(self.caps, z))
        if not (maximum > 0 and math.isfinite(maximum) and gap <= 1e-12):
            raise ValueError("invalid maximum or volume transpose identity")
        return dict(pairing=lhs, cap_penalty=penalty, maximum_adjoint_norm=maximum,
                    adjoint_defect=gap, physical_l1_lower=max(0., (min(lhs, rhs)-penalty)/maximum))

    def objective(self, y):
        """Half p-norm squared minus reward, in coordinates y=sqrt(v) z."""
        y = y.reshape(self.q.shape)
        z = y / self.sqrt_v
        w = self.transpose(z)
        sizes = np.linalg.norm(w, axis=1)
        norm = float(np.linalg.norm(sizes, ord=self.p))
        grad_w = w * ((sizes / norm)**(self.p-2))[:, None] if norm else np.zeros_like(w)
        mapped = self.d @ (grad_w / self.v[:, None]).ravel()
        lengths = np.linalg.norm(y, axis=1)
        direction = np.divide(y, lengths[:, None], out=np.zeros_like(y), where=lengths[:, None] > 0)
        reward = np.sum(y * self.sqrt_v * self.q) - self.caps @ lengths
        gradient = ((mapped.reshape(y.shape) - self.q) * self.sqrt_v
                    + self.caps[:, None] * direction)
        return 0.5*norm**2 - reward, gradient.ravel()

    def witnesses(self):
        z = self.q / np.sqrt(np.sum(self.v*self.q**2, axis=1))[:, None]
        initial = self.certificate(z)
        norm = np.linalg.norm(np.linalg.norm(self.transpose(z), axis=1), ord=self.p)
        scale = (initial["pairing"] - initial["cap_penalty"]) / norm**2
        if scale <= 0:
            return z, z.copy()

        def objective(y):
            value, grad = self.objective(scale*y)
            return value / scale, grad

        result = minimize(objective, (z*self.sqrt_v).ravel(), jac=True, method="L-BFGS-B",
                          options={"maxiter": 80})
        if not np.isfinite(result.x).all():
            raise ValueError("nonfinite dual witness")
        # No convergence or optimality assumption enters the certificate.
        return z, result.x.reshape(z.shape) / self.sqrt_v


def relative_lower(physical, scale, uncertainty):
    return max(0., physical - uncertainty) / (scale + uncertainty)
