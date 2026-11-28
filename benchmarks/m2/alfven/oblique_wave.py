"""The two C02 circular Alfvén waves and their moving-cell analytic averages."""

import math
from fractions import Fraction
from math import isqrt

from fourier_cell import UNIT, Average, cell_average, cross, dot, outward, tau_interval

K = (1, 2, 3)
LENGTH = math.sqrt(14)
GUIDE = tuple(k / LENGTH for k in K)
E1 = (2 / math.sqrt(5), -1 / math.sqrt(5), 0.0)
E2 = cross(GUIDE, E1)
AMPLITUDE = 0.1
PRESSURE = 0.1
GAMMA = 5 / 3
END = 1 / LENGTH


def speed(value):
    if type(value) is not int or value not in (0, 1):
        raise ValueError(
            "parallel velocity must select the travelling (0) or standing (1) wave"
        )
    return value


def primitive(cosine, sine, parallel):
    """Reconstruct the physical point fields or their linear volume averages."""
    parallel = speed(parallel)
    transverse = tuple(AMPLITUDE * (a * sine + b * cosine) for a, b in zip(E1, E2))
    velocity = tuple(parallel * n + b for n, b in zip(GUIDE, transverse))
    field = tuple(n + b for n, b in zip(GUIDE, transverse))
    energy = PRESSURE / (GAMMA - 1) + (parallel**2 + 1) / 2 + AMPLITUDE**2
    return {
        "rho": 1.0,
        "pressure": PRESSURE,
        "phi": 0.0,
        "velocity": velocity,
        "magnetic": field,
        "potential": tuple(b / (math.tau * LENGTH) for b in transverse),
        "energy_density": energy,
    }


def point(position, time, parallel):
    if len(position) != 3 or not all(map(math.isfinite, (*position, time))):
        raise ValueError("finite physical spacetime coordinate required")
    phase = math.tau * (dot(K, position) + LENGTH * (1 - speed(parallel)) * time)
    return primitive(math.cos(phase), math.sin(phase), parallel)


def phase_at_time(time, parallel):
    """Bound the physical-time phase in turns for the actual retained time."""
    t = Fraction(time) * (1 - speed(parallel))
    low = isqrt(14 * UNIT**2)
    return tuple(sorted((t * low / UNIT, t * (low + 1) / UNIT)))


def mean_state(vertices, faces, parallel, *, time=None, period_fraction=None):
    """Exactly one time convention: physical binary/rational time or symbolic t/T."""
    if (time is None) == (period_fraction is None):
        raise ValueError("supply exactly one time convention")
    parallel = speed(parallel)
    if time is None:
        low = high = Fraction(period_fraction) * (1 - parallel)
    else:
        low, high = phase_at_time(time, parallel)
    harmonics = cell_average(vertices, faces, K, (low + high) / 2)
    error = tau_interval()[1] * (high - low) / 2

    def widen(pair):
        return outward(pair[0] - error, False), outward(pair[1] + error, True)

    harmonic = Average(widen(harmonics.cosine), widen(harmonics.sine), harmonics.volume)
    cosine = float(sum(harmonic.cosine) / 2)
    sine = float(sum(harmonic.sine) / 2)
    state = primitive(cosine, sine, parallel)
    v = float(harmonic.volume)
    # The evolution stores point potential at the moving centroid. A mean
    # potential is only a diagnostic and is named separately at this boundary.
    state["mean_potential"] = state.pop("potential")
    state["conserved"] = tuple(
        v * q for q in (1.0, *state["velocity"], state["energy_density"])
    )
    state["pressure_from_cell_averages"] = (GAMMA - 1) * (
        state["energy_density"]
        - (
            dot(state["velocity"], state["velocity"])
            + dot(state["magnetic"], state["magnetic"])
        )
        / 2
    )
    return harmonic, state
