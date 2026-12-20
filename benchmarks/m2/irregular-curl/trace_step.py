"""One static correction to the shared face potential. See PROTOCOL.md."""

import numpy as np

from m2b_o02 import face_divergence


def face_weights(mesh):
    """Two generator-to-face pyramid volumes using the stored periodic lift."""
    sites = mesh["generators"]
    delta = sites[mesh["right"]] + mesh["image"] - sites[mesh["left"]]
    heights = np.sum(delta * mesh["normal"], axis=1)
    weights = mesh["area"] * heights / 3
    if not (np.all(weights > 0) and abs(weights.sum() - mesh["vol"].sum()) <= 1e-12):
        raise ValueError("invalid Voronoi face mass partition")
    return weights


def curl(mesh, traces):
    """One oriented Stokes exchange per shared polygon."""
    exchange = mesh["area"][:, None] * np.cross(mesh["normal"], traces)
    integrated = np.zeros_like(mesh["cell"])
    np.add.at(integrated, mesh["left"], exchange)
    np.add.at(integrated, mesh["right"], -exchange)
    return integrated / mesh["vol"][:, None]


def curl_adjoint(mesh, field, weights):
    jump = field[mesh["left"]] - field[mesh["right"]]
    return np.cross(jump, mesh["normal"]) * (mesh["area"] / weights)[:, None]


def divergence_adjoint(mesh, values):
    left, right = mesh["left"], mesh["right"]
    factor = 0.5 * mesh["area"] * (values[left] - values[right])
    contribution = factor[:, None] * mesh["normal"]
    integrated = np.zeros_like(mesh["cell"])
    # Both owners enter the arithmetic mean with coefficient +1/2.
    np.add.at(integrated, left, contribution)
    np.add.at(integrated, right, contribution)
    return integrated / mesh["vol"][:, None]


def step(mesh, field):
    """Return one trace increment and an orthogonal-residual certificate."""
    weights = face_weights(mesh)
    volume = mesh["vol"]
    q = face_divergence(mesh, field)
    gradient = curl_adjoint(mesh, divergence_adjoint(mesh, q), weights)
    s = face_divergence(mesh, curl(mesh, gradient))
    den = float(np.sum(volume * s**2))
    num = float(np.sum(volume * q * s))
    norm_squared = float(np.sum(weights[:, None] * gradient**2))
    defect = abs(num - norm_squared) / max(1.0, norm_squared)
    if not (np.isfinite(den) and defect <= 1e-12):
        raise ValueError("inconsistent weighted adjoint")
    alpha = num / den if den else 0.0
    residual = q - alpha * s
    minimum = float(np.sqrt(np.average(residual**2, weights=volume)))
    orthogonality = abs(float(np.sum(volume * residual * s))) / max(1.0, abs(num))
    if not (np.isfinite(minimum) and orthogonality <= 1e-12):
        raise ValueError("invalid line minimum")
    return -alpha * gradient, dict(alpha=alpha, minimum_face_rms=minimum,
                                   adjoint_defect=defect, orthogonality=orthogonality)
