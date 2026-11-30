"""Registered F02 compact magnetic fields in a periodic unit cube."""

import math
from fractions import Fraction as F

if __package__:
    from ..alfven.fourier_cell import cross, tau_interval
    from .one_box import FLOW, vector
else:
    from fourier_cell import cross, tau_interval
    from one_box import FLOW, vector

AMPLITUDE = F(1, 1000)
SPHERE_RADIUS = F(1, 5)
TUBE_RADIUS = F(3, 10)
TUBE_AXES = {"tube_x": 0, "tube_y": 1, "tube_z": 2}


def profile(kind):
    if kind == "sphere":
        return SPHERE_RADIUS, (1, 2, 3), (0, 1, 2)
    if kind not in TUBE_AXES:
        raise ValueError("unknown F02 field")
    axis = TUBE_AXES[kind]
    return (
        TUBE_RADIUS,
        tuple(int(i == axis) for i in range(3)),
        tuple(i for i in range(3) if i != axis),
    )


def center(time):
    time = F(time)
    if not 0 <= time <= 1:
        raise ValueError("F02 time outside the registered crossing")
    return tuple(F(1, 2) + time * v for v in FLOW)


def point(position, time, kind):
    """Evaluate point A and curl A. Preserve both singular sets of an axial tube."""
    radius, axis, transverse = profile(kind)
    offset = [x - c for x, c in zip(vector(position), center(time))]
    delta = [
        v - (v + F(1, 2)) // 1 if i in transverse else F(0)
        for i, v in enumerate(offset)
    ]
    squared = sum(q * q for q in delta)
    normalization = math.sqrt(sum(n * n for n in axis))
    direction = tuple(v / normalization for v in axis)
    zero = (0.0, 0.0, 0.0)
    if kind == "sphere":
        s = squared / radius**2
        if s >= 1:
            return {"a": zero, "b": zero, "region": "surface" if s == 1 else "outside"}
        amplitude = AMPLITUDE * (1 - s) ** 4
        slope = -8 * AMPLITUDE * (1 - s) ** 3 / radius**2
        gradient = tuple(float(slope * d) for d in delta)
        region = "interior"
    else:
        if squared > radius**2:
            return {"a": zero, "b": zero, "region": "outside"}
        if squared == 0:
            return {
                "a": tuple(float(AMPLITUDE * radius * a) for a in axis),
                "b": None,
                "region": "axis",
            }
        if squared == radius**2:
            return {"a": zero, "b": None, "region": "surface"}
        distance = math.hypot(*map(float, delta))
        # Rationalize R-r to retain a thin positive layer just inside the edge.
        amplitude = float(AMPLITUDE * (radius**2 - squared)) / (
            float(radius) + distance
        )
        # Use the largest offset as scale, including at a subnormal displacement.
        length_scale = max(map(abs, delta))
        scaled = [float(d / length_scale) for d in delta]
        scaled_length = math.hypot(*scaled)
        gradient = tuple(-float(AMPLITUDE) * d / scaled_length for d in scaled)
        region = "interior"
    return {
        "a": tuple(float(amplitude) * d for d in direction),
        "b": cross(gradient, direction),
        "region": region,
    }


def box_energy(kind):
    """Enclose the exact continuum integral of |B|²/2 over one unit period."""
    radius, _, _ = profile(kind)
    if kind == "sphere":
        radial = sum(F((-1) ** k * math.comb(6, k), 5 + 2 * k) for k in range(7))
        factor = F(128, 3) * AMPLITUDE**2 * radius * radial
    else:
        factor = AMPLITUDE**2 * radius**2 / 4
    return tuple(factor * tau for tau in tau_interval())
