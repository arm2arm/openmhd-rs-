"""One shared-potential step for the three frozen divergence maps."""

import numpy as np

from m2c_reduce_localized_refinement import DIVERGENCES, require


TOL = 1.e-12


def relative_error(x, y):
    return float(abs(x-y) / max(1., abs(x), abs(y)))


class Operators:
    """All scalar and vector cell products carry the native cell volume."""

    def __init__(self, mesh):
        self.v = mesh["vol"]
        l, r = self.l, self.r = mesh["left"], mesh["right"]
        self.area, self.normal = mesh["area"], mesh["normal"]
        self.area_vector = self.area[:, None] * self.normal
        sites = mesh["generators"]
        delta = sites[r] + mesh["image"] - sites[l]
        self.mass = np.sum(self.area_vector * delta, axis=1) / 3
        require(np.all(self.mass > 0) and abs(self.mass.sum()-self.v.sum()) <= TOL,
                "face pyramid partition")

        # Directed incidences, each expressed in the owner's periodic chart.
        owner, peer = np.r_[l, r], np.r_[r, l]
        center = mesh["cell"]
        offsets = center[r] + mesh["image"] - center[l]
        self.dx = np.vstack((mesh["face"] - center[l], mesh["face"] - (center[r] + mesh["image"])))
        self.owner, self.peer = owner, peer
        self.coefficient = np.empty_like(self.dx)
        self.anchor = np.empty(len(self.v), dtype=int)
        weight = np.sqrt(np.tile(self.area, 2))
        positions = np.vstack((offsets, -offsets))
        order = np.lexsort((peer, owner))
        starts = np.searchsorted(owner[order], np.arange(len(self.v)+1))
        for i, (start, stop) in enumerate(zip(starts, starts[1:])):
            ix = order[start:stop]
            require(len(ix) >= 4, "incomplete linear fit")
            self.anchor[i] = peer[ix[0]]
            h = np.cbrt(self.v[i])
            basis = np.column_stack((np.ones(len(ix)), positions[ix]/h))
            w = weight[ix, None]
            q, upper = np.linalg.qr(w * basis, mode="reduced")
            coefficients = np.linalg.solve(upper, q.T).T * w
            self.coefficient[ix] = coefficients[:, 1:] / h
        self.first = self.anchor[owner]

    def gradient(self, field):
        # The free intercept removes a common shift of all neighbouring data.
        values = field[self.peer] - field[self.first]
        out = np.zeros((len(field), 3, 3))  # owner, coordinate, field component
        np.add.at(out, self.owner, self.coefficient[:, :, None] * values[:, None, :])
        return out

    def limiter(self, field):
        low, high = field.copy(), field.copy()
        np.minimum.at(low, self.owner, field[self.peer])
        np.maximum.at(high, self.owner, field[self.peer])
        diff = np.einsum("ij,ijk->ik", self.dx, self.gradient(field)[self.owner])
        limits = np.where(diff > 0, (high-field)[self.owner], (low-field)[self.owner])
        ratios = np.divide(limits, diff, out=np.ones_like(diff), where=diff != 0)
        alpha = np.ones_like(field)
        np.minimum.at(alpha, self.owner, ratios)
        require(np.all((0 <= alpha) & (alpha <= 1)), "componentwise limiter")
        return alpha

    def scatter(self, flux):
        out = np.zeros((len(self.v), flux.shape[1]))
        np.add.at(out, self.l, flux)
        np.add.at(out, self.r, -flux)
        return out / self.v[:, None]

    def curl(self, traces):
        return self.scatter(np.cross(self.area_vector, traces))

    def curl_adjoint(self, field):
        return np.cross(field[self.l]-field[self.r], self.area_vector) / self.mass[:, None]

    def apply(self, field, alpha):
        gradient = self.gradient(field)
        ls = np.trace(gradient, axis1=1, axis2=2)
        midpoint = (field[self.l] + field[self.r]) / 2
        limited = gradient * alpha[:, None, :]
        shifts = np.einsum("ij,ijk->ik", self.dx, limited[self.owner])
        left, right = np.split(shifts, 2)
        faces = np.stack((midpoint, midpoint+(left+right)/2), axis=1)
        flux = np.einsum("ij,ikj->ik", self.area_vector, faces)
        return np.column_stack((ls, self.scatter(flux)))

    def adjoint(self, values, alpha):
        """Reverse the limited gradient and both shared face averages."""
        ls, mean, limited = values.T
        grad = (ls*self.v)[:, None, None] * np.eye(3)
        face = self.area_vector / 2
        full = mean + limited
        midpoint = (full[self.l]-full[self.r])[:, None] * face
        weighted = np.zeros_like(values)
        np.add.at(weighted, self.owner, np.tile(midpoint, (2, 1)))
        jump = (limited[self.l]-limited[self.r])[:, None] * face
        slope = np.tile(jump, (2, 1)) * alpha[self.owner]
        np.add.at(grad, self.owner, self.dx[:, :, None] * slope[:, None, :])
        reverse = np.einsum("ij,ijk->ik", self.coefficient, grad[self.owner])
        np.add.at(weighted, self.peer, reverse)
        np.add.at(weighted, self.first, -reverse)
        return weighted / self.v[:, None]

    def dot(self, a, b):
        return float(np.sum(self.v[:, None] * a * b))

    def check_adjoint(self, alpha):
        # Deterministic nonsymmetric probes, independent of the analytic target.
        probe = np.sin(np.arange(len(self.v)*3).reshape(-1, 3) + 0.375)
        face = np.cos(np.arange(len(self.mass)*3).reshape(-1, 3) + 0.75)
        measured = self.apply(probe, alpha)
        defects = {"curl": relative_error(self.dot(probe, self.curl(face)),
                                          np.sum(self.mass[:, None] * self.curl_adjoint(probe) * face))}
        for j, op in enumerate(DIVERGENCES):
            dual = np.zeros_like(probe)
            dual[:, j] = np.cos(np.arange(len(self.v)) + j)
            defects[op] = relative_error(self.dot(measured, dual), self.dot(probe, self.adjoint(dual, alpha)))
        require(max(defects.values()) <= TOL, "volume adjoints")
        return defects

    def step(self, field, alpha):
        q = self.apply(field, alpha)
        gradient = self.curl_adjoint(self.adjoint(q, alpha))
        s = self.apply(self.curl(gradient), alpha)
        den, num = self.dot(s, s), self.dot(q, s)
        joint = relative_error(num, np.sum(self.mass[:, None] * gradient**2))
        require(joint <= TOL and np.isfinite(den), "joint adjoint")
        length = num / den if den else 0.
        increment = self.curl(-length * gradient)
        new = field + increment
        prediction = self.apply(new, alpha)
        residual = q - length*s
        defect = abs(self.dot(residual, s)) / max(1., abs(num))
        budget = float(max(abs(np.sum(increment * self.v[:, None], axis=0))))
        gap = float(np.max(abs(prediction-residual)))
        require(defect <= TOL and budget <= TOL and gap <= TOL * max(1., np.max(abs(residual))),
                "joint minimum and pairing")
        return new, prediction, dict(length=length, adjoint=joint, orthogonality=defect,
                                     exchange_budget=budget, prediction_gap=gap)
