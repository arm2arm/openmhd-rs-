"""Piecewise transpose of the actual componentwise limited-face divergence."""

import numpy as np

from feasibility import Problem
from m2c_reduce_localized_refinement import require


def selections(ops, field, shifts):
    """Return alpha, the selected incidence and the extremal peer per component.

    Directed face indices run through the left owners and then the right.
    The sentinel len(owner) denotes the constant branch.
    """
    owner, peer = ops.owner, ops.peer
    low, high = field.copy(), field.copy()
    np.minimum.at(low, owner, field[peer])
    np.maximum.at(high, owner, field[peer])
    delta = np.where(shifts > 0, (high-field)[owner], (low-field)[owner])
    ratios = np.divide(delta, shifts, out=np.ones_like(shifts), where=shifts != 0.)
    alpha = np.ones_like(field)
    np.minimum.at(alpha, owner, ratios)
    require(np.all((0 <= alpha) & (alpha <= 1)), "bounded limiter")

    count = len(owner)
    take = (ratios < 1.) & (ratios == alpha[owner])
    face = np.full(field.shape, count, dtype=int)
    np.minimum.at(face, owner, np.where(take, np.arange(count)[:, None], count))
    selected = np.minimum(face, count-1)
    upward = np.take_along_axis(shifts, selected, axis=0) > 0.
    extreme = np.where(upward, high, low)
    candidates = np.where(field[peer] == extreme[owner], peer[:, None], len(field))
    nearest = np.full(field.shape, len(field), dtype=int)
    np.minimum.at(nearest, owner, candidates)
    local = np.arange(len(field))[:, None]
    chosen = np.where((alpha == 1.) | (field == extreme), local, nearest)
    require(np.all(chosen < len(field)), "selected extremum")
    return alpha, face, chosen


class Limited:
    """Forward response and its volume adjoint on one active branch."""

    def __init__(self, ops, field):
        self.ops = ops
        gradient = ops.gradient(field)
        self.shifts = np.einsum("ij,ijk->ik", ops.dx, gradient[ops.owner])
        self.alpha, self.face, self.chosen = selections(ops, field, self.shifts)
        self.value = ops.apply(field, self.alpha)[:, 2]

    def adjoint(self, dual):
        ops = self.ops
        frozen = np.zeros_like(self.alpha)
        frozen[:, 2] = dual
        result = ops.adjoint(frozen, self.alpha)
        # Reverse the extra dependence through alpha. Each incident face
        # contributes half its oriented flux times the change of extrapolation.
        jump = 0.5 * (dual[ops.l]-dual[ops.r])[:, None] * ops.area_vector
        d_alpha = np.zeros_like(self.alpha)
        np.add.at(d_alpha, ops.owner, self.shifts * np.tile(jump, (2, 1)))
        # A selected owner has identically zero numerator on this branch.
        i, k = np.nonzero(self.chosen != np.arange(len(dual))[:, None])
        selected = self.face[i, k]
        v = self.shifts[selected, k]
        require(np.all(v != 0.), "nonzero active extrapolation")
        factor = d_alpha[i, k] / v
        extra = np.zeros_like(result)
        np.add.at(extra, (self.chosen[i, k], k), factor)
        extra[i, k] -= factor
        # The denominator v is the chosen face displacement dotted with
        # the same one-ring gradient. Transpose its neighbour differences.
        grad = np.zeros((len(dual), 3, 3))
        grad[i, :, k] = -(factor*self.alpha[i, k])[:, None] * ops.dx[selected]
        coeff = np.einsum("ij,ijk->ik", ops.coefficient, grad[ops.owner])
        np.add.at(extra, ops.peer, coeff)
        np.add.at(extra, ops.first, -coeff)
        return result + extra / ops.v[:, None]


class Nonlinear(Problem):
    """Keep the original three ratios and add a fresh limited RMS at every call."""

    def __init__(self, ops, initial, target, limits):
        super().__init__(ops, initial, target, limits[:2])
        self.ops = ops
        self.limited_cap = limits[2]
        require(np.isfinite(self.limited_cap) and self.limited_cap > 0., "positive limited cap")

    def objective(self, x):
        objective, gradient = super().objective(x)
        field = self.initial + (self.c @ (self.factor*x)).reshape(-1, 3)
        response = Limited(self.ops, field)
        rms = float(np.sqrt(self.v @ (response.value**2)))
        require(np.isfinite(rms), "finite limited RMS")
        violation = rms / self.limited_cap - (1.-1.e-4)
        if violation <= 0.:
            return objective, gradient
        dual = (violation / (self.limited_cap*rms)) * response.value
        weighted = self.v[:, None] * response.adjoint(dual)
        gradient += self.factor * (self.c.T @ weighted.ravel())
        return objective + 0.5*violation**2, gradient
