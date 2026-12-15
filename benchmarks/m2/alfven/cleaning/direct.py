"""Direct small-system oracle for one moving B01 magnetic interval."""
from dataclasses import dataclass
import math

import numpy as np

import donor
import moving_rate
import physical_flux
import scalar
import screen
import surface_rate
from advective import GUIDE, auxiliary, error, gradient
from replay import require
from scalar import FIELD, PHI, POTENTIAL
from screen_limits import ABSOLUTE, FLOOR, NORMAL


def direct(op, defect, h):
    """Solve the component-major normal equations and check in cell order."""
    n = len(op.volume)
    require(op.g.shape == (3, n, n) and defect.shape == (n, 3) and np.isfinite(defect).all()
            and np.isfinite(op.g).all() and np.isfinite(op.volume).all() and np.all(op.volume > 0)
            and math.isfinite(h) and h > 0, "direct inputs")
    x, y, z = op.g
    zero = np.zeros_like(x)
    curl = np.block([[zero, -z, y], [z, zero, -x], [-y, x, zero]])
    weight = np.tile(op.volume, 3)
    gram = curl.T @ (weight[:, None]*curl)
    diagonal = np.diag(gram).copy()
    require(np.isfinite(gram).all() and np.all(diagonal > 0), "positive finite screen")
    gram[np.diag_indices(3*n)] += diagonal
    rhs = h*(curl.T @ (weight*defect.T.ravel()))
    scale = float(np.linalg.norm(rhs))
    require(math.isfinite(scale), "finite forcing")
    increment = (np.linalg.solve(gram, rhs).reshape(3, n).T if scale > FLOOR else np.zeros((n, 3)))
    require(np.isfinite(increment).all(), "finite increment")
    # Use a second assembly for the action, the diagonal and the right-hand side.
    reference = h*op.dual(defect)
    action = op.dual(op.apply(increment)) + op.diagonal()*increment
    norm = float(np.linalg.norm(reference))
    require(math.isfinite(norm) and (norm > FLOOR) == (scale > FLOOR), "forcing floor")
    relative = float(np.linalg.norm(action-reference)) / (norm if norm > FLOOR else 1.)
    require(math.isfinite(relative) and relative <= NORMAL, "direct residual")
    return increment, relative, norm


@dataclass
class Operators:
    curl: screen.Curl
    transport: donor.Faces
    faces: physical_flux.Mesh
    movement: surface_rate.Motion

    @classmethod
    def build(cls, *args, **kwargs):
        return cls(screen.assemble(*args, **kwargs), donor.motion(*args, **kwargs),
                   physical_flux.mesh(*args, **kwargs), surface_rate.motion(*args, **kwargs))


def rate(mesh, points, state, origin, reference, h):
    """Rebuild every source from reconstructed fields and supplied gas integrals."""
    potential = state[:, POTENTIAL]
    volume = mesh.curl.volume
    velocity, jac = auxiliary(points, volume, state, origin)
    guide = gradient(points, volume, state[:, PHI]) + np.cross(velocity-reference, GUIDE)
    distortion = -np.einsum("nij,ni->nj", jac, potential)
    slope = donor.slopes(points, volume, potential)
    limited = donor.limiter(mesh.transport, potential, slope)
    advection = donor.rate(mesh.transport, potential, limited, mesh.transport.velocity-velocity)
    emf, target, net, *_ = physical_flux.components(mesh.faces, volume, state, velocity, reference)
    error(net.sum(axis=0), "induction conservation", physical_flux.EMF)
    raw = guide + distortion + emf + advection
    field, polynomial, surface, dilation, closure = moving_rate.evaluate(points, potential, mesh.movement)
    error(field+GUIDE-state[:, FIELD], "moving field", ABSOLUTE)
    error(closure, "area vector derivative", ABSOLUTE)
    defect = target - (polynomial+surface+dilation) - mesh.curl.apply(raw)
    correction, residual, rhs = direct(mesh.curl, defect, h)
    div = scalar.fit_divergence(points, volume, state)[0]
    cleaning = scalar.source(volume, state, div)[0]
    return raw, cleaning, correction, dict(normal=residual, rhs=rhs, faces=len(mesh.faces.left))


def materialize(op, gas, potential, phi):
    require(gas.shape == (len(op.volume), 5), "five gas integrals")
    state = np.column_stack((gas, potential, phi, op.apply(potential)+GUIDE))
    require(state.shape == (len(op.volume), 12) and np.isfinite(state).all(), "finite stage")
    return state


def measure(values, recorded):
    potential, phi, field = values
    return dict(potential=error(potential-recorded[:, POTENTIAL], "potential"),
                scalar=error(phi-recorded[:, PHI], "cleaning"),
                field=error(field-recorded[:, FIELD], "magnetic field", ABSOLUTE))


def step(dt, before, after, predicted_gas, reference):
    """Exclude predictor A, phi, B and all corrected quantities from the inputs."""
    require(math.isfinite(dt) and dt > 0, "step duration")
    initial, old_points, data, old_origin = before
    terminal, new_points, star_origin = after
    require(data.shape == (len(initial.curl.volume), 9), "opening gas, potential and cleaning only")
    a, phi = data[:, POTENTIAL], data[:, PHI]
    base = materialize(initial.curl, data[:, :5], a, phi)
    r0, f0, z0, old = rate(initial, old_points, base, old_origin, reference, dt)
    star = materialize(terminal.curl, predicted_gas, a+dt*r0+z0, phi+dt*f0)
    r1, f1, z1, second = rate(terminal, new_points, star, star_origin, reference, .5*dt)
    raw = a + (.5*dt)*(r0+r1)
    potential = raw+.5*z0+z1
    final = (potential, phi+(.5*dt)*(f0+f1), terminal.curl.apply(potential)+GUIDE)
    predictor = (star[:, POTENTIAL], star[:, PHI], star[:, FIELD])
    return base[:, FIELD], predictor, final, raw, z1, old, second
