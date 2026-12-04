"""Reproduce the C2 analytic fixtures directly from proper-variable ideal MHD."""

import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path


SCHEMA = "openmhd-c2-comoving-analytic-v1"


def vector(word_list):
    x, y, z = map(Fraction, word_list)
    return x, y, z


def scale(vector, factor):
    return tuple(value * factor for value in vector)


def dot(left, right):
    return sum(a * b for a, b in zip(left, right))


def serialize(values):
    return {key: [str(x) for x in value] if isinstance(value, tuple) else str(value)
            for key, value in values.items()}


def uniform_expansion(case):
    a0 = Fraction(case["scale_factor_initial"])
    a1 = Fraction(case["scale_factor_final"])
    gamma = Fraction(case["gamma"])
    mass = Fraction(case["cell_mass"])
    volume = Fraction(case["comoving_volume"])
    u0 = Fraction(case["initial_specific_thermal_energy"])
    q = vector(case["specific_canonical_momentum"])
    bc = vector(case["comoving_magnetic_field"])
    exponent = 3 * (gamma - 1)
    if a0 <= 0 or a1 <= a0 or gamma <= 1 or mass <= 0 or volume <= 0 or u0 <= 0 or exponent.denominator != 1:
        raise ValueError("invalid uniform expansion reference")
    # Use the physical adiabatic law and conserved magnetic flux.
    u1 = u0 * (a0 / a1) ** int(exponent)
    rhoc = mass / volume
    physical_density = rhoc / a1**3
    physical_field = scale(bc, 1 / a1**2)

    def energy(a, u):
        physical_velocity = scale(q, 1 / a)
        physical_magnetic = scale(bc, 1 / a**2)
        physical_volume = volume * a**3
        return a**2 * (mass * (u + dot(physical_velocity, physical_velocity) / 2)
                       + physical_volume * dot(physical_magnetic, physical_magnetic) / 2)

    return dict(comoving_density=rhoc, initial_scaled_energy=energy(a0, u0), final_scaled_energy=energy(a1, u1),
                final_peculiar_velocity=scale(q, 1 / a1), final_physical_density=physical_density,
                final_physical_pressure=(gamma - 1) * physical_density * u1, final_physical_field=physical_field,
                final_specific_thermal_energy=u1, canonical_momentum=scale(q, mass))


def moving_face(case):
    a = Fraction(case["scale_factor"])
    gamma = Fraction(case["gamma"])
    hubble = Fraction(case["hubble_rate"])
    rhoc = Fraction(case["comoving_density"])
    u = Fraction(case["specific_thermal_energy"])
    v = vector(case["peculiar_velocity"])
    bc = vector(case["comoving_magnetic_field"])
    normal = vector(case["face_normal"])
    w = Fraction(case["face_comoving_normal_speed"])
    g = vector(case["gravity_kernel"])
    if a <= 0 or gamma <= 1 or rhoc <= 0 or u <= 0 or dot(normal, normal) != 1:
        raise ValueError("invalid moving-face reference")
    density = rhoc / a**3
    b = scale(bc, 1 / a**2)
    magnetic_energy = dot(b, b) / 2
    pressure = (gamma - 1) * density * u + magnetic_energy
    energy = density * (u + dot(v, v) / 2) + magnetic_energy

    def physical_flux(n, speed):
        vn, bn = dot(v, n), dot(b, n)
        relative = vn - a * speed
        return dict(mass_flux=a**2 * density * relative,
                    canonical_momentum_flux=tuple(a**3 * (density * vk * relative + pressure * nk - bk * bn)
                                                  for vk, nk, bk in zip(v, n, b)),
                    scaled_energy_flux=a**4 * (energy * relative + pressure * vn - dot(v, b) * bn),
                    comoving_field_flux=tuple(a * (bk * relative - vk * bn) for vk, bk in zip(v, b)))

    flux = physical_flux(normal, w)
    expected_reverse = {key: scale(value, -1) if isinstance(value, tuple) else -value for key, value in flux.items()}
    if physical_flux(scale(normal, -1), -w) != expected_reverse:
        raise ValueError("the shared-face flux sign check failed")
    # Differentiate physical adiabatic cooling and the proper magnetic
    # energy in a fixed comoving volume, then differentiate the energy scale.
    thermal = density * u
    scaled_expansion = a**5 * hubble * ((2 - 3 * (gamma - 1)) * thermal + magnetic_energy)
    return dict(flux, comoving_total_pressure=a**3 * pressure, canonical_momentum_source=scale(g, rhoc / a),
                scaled_gravitational_work=rhoc * dot(v, g), scaled_expansion_source=scaled_expansion)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registration", type=Path)
    parser.add_argument("case")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    body = args.registration.read_bytes()
    registration = json.loads(body)
    if registration["schema"] != SCHEMA:
        raise ValueError("unexpected cosmological reference schema")
    case = registration["cases"][args.case]
    methods = {"uniform-expansion": uniform_expansion, "moving-face": moving_face}
    observed = serialize(methods[case["kind"]](case["input"]))
    if observed != case["expected"]:
        raise ValueError(f"{args.case} differs from its registered exact values: {observed}")
    report = dict(schema=SCHEMA, registration_sha256=sha256(body).hexdigest(),
                  source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  case=args.case, observed=observed, passed=True)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, sort_keys=True)
        stream.write("\n")


if __name__ == "__main__":
    main()
