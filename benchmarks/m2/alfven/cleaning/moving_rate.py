"""Differentiate a quadratic face curl with fixed cell-carried input samples."""
import math

import numpy as np

from advective import GUIDE, error
from donor import dot
from face_fan import times
from replay import require
from scalar import FIELD, POTENTIAL, images
from screen import products
from surface_rate import symmetric


LIMIT = 2.e-12


def jets(points, values, movement):
    """Use SVD factors to differentiate a weighted least-squares fit."""
    coeff, derivative = np.empty((2, len(points), 10, 3))
    for i, size in enumerate(np.cbrt(movement.volume)):
        ids, delta, w = images(points, i, 4.*size)
        p = delta/size
        dp = (movement.velocity[ids]-movement.velocity[i])/size
        base = np.column_stack((np.ones(len(ids)), p, products(p)))
        rate = np.column_stack((np.zeros(len(ids)), dp, symmetric(p, dp)))
        # The polynomial chart can stay fixed. The kernel radius cannot.
        dg = (dot(p, p)*movement.dilation[i]/3.-dot(p, dp))/8.
        dw = 2.*np.sqrt(w)*dg
        matrix = w[:, None]*base
        change = dw[:, None]*base+w[:, None]*rate
        u, s, vt = np.linalg.svd(matrix, full_matrices=False)
        require(len(s) == 10 and s[-1] > 1.e-13*s[0], "rank of moving quadratic fit")
        inverse = (vt.T/s) @ u.T
        y = values[ids]-values[i]
        fit = inverse @ (w[:, None]*y)
        residue = w[:, None]*y-matrix @ fit
        forcing = dw[:, None]*y-change @ fit
        derivative[i] = inverse @ forcing + (inverse @ inverse.T) @ (change.T @ residue)
        coeff[i] = fit
        coeff[i, 0] += values[i]
    return coeff, derivative


def evaluate(points, values, movement):
    fit, change = jets(points, values, movement)
    m = movement
    owners = np.r_[m.left, m.right]

    def both(basis, coefficients):
        out = np.einsum("fi,fij->fj", basis, coefficients[owners])
        a, b = np.split(out, 2)
        return .5*(a+b)

    potential = both(m.basis, fit)
    field = m.divergence(np.cross(m.normal, potential))
    polynomial = m.divergence(np.cross(m.normal, both(m.basis, change)))
    surface = m.divergence(np.cross(m.normal, both(m.basis_rate, fit))
                           + np.cross(m.normal_rate, potential))
    volume = -times(m.dilation, field)
    closure = m.divergence(times(m.basis_rate[:len(m.left), 0], m.normal)
                           + times(m.basis[:len(m.left), 0], m.normal_rate))
    return field, polynomial, surface, volume, closure


def audit(points, movement, state, source):
    field, polynomial, surface, volume, closure = evaluate(points, state[:, POTENTIAL], movement)
    rate = polynomial+surface+volume
    delta = rate-source[:, 3:6]
    mean = movement.volume @ (rate+times(movement.dilation, field))
    return dict(**movement.report, faces=len(movement.left),
                field=error(field+GUIDE-state[:, FIELD], "moving field", LIMIT),
                rate=error(delta, "moving derivative", LIMIT),
                closure=error(closure, "area vector derivative", LIMIT),
                mean=error(mean, "mean field derivative", LIMIT),
                fixed_fit=error(delta-polynomial, "fixed fit", math.inf),
                fixed_surface=error(delta-surface, "fixed surface", math.inf),
                fixed_volume=error(delta-volume, "fixed volume", math.inf))
