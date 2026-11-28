"""Export the C02 analytic solution on two exact cells and four actual clocks."""

from fractions import Fraction

from oblique_wave import END, K, mean_state, point

BOX_FACES = [
    (0, 4, 6, 2),
    (1, 3, 7, 5),
    (0, 1, 5, 4),
    (2, 6, 7, 3),
    (0, 2, 3, 1),
    (4, 5, 7, 6),
]
TETRA_FACES = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]


def reference_cells():
    # An asymmetric product cell that crosses the periodic boundary in x.
    center = (Fraction(31, 32), Fraction(5, 16), Fraction(1, 8))
    widths = (Fraction(1, 8), Fraction(3, 32), Fraction(5, 64))
    box = [
        tuple(
            x + (1 if i & (1 << axis) else -1) * h / 2
            for axis, (x, h) in enumerate(zip(center, widths))
        )
        for i in range(8)
    ]
    # Four affinely independent dyadic vertices in their common Euclidean chart.
    # A tetrahedron centroid is the unweighted arithmetic mean of its vertices.
    skew = [
        tuple(Fraction(x, 64) for x in v)
        for v in [(50, 7, 20), (63, 8, 23), (56, 17, 19), (51, 12, 31)]
    ]
    return [
        ("seam-box", box, BOX_FACES, center),
        (
            "skew-tetrahedron",
            skew,
            TETRA_FACES,
            tuple(sum(p[j] for p in skew) / 4 for j in range(3)),
        ),
    ]


def compute(name):
    parallel = {"travelling": 0, "standing": 1}[name]
    rows = []
    for shape, vertices, faces, centroid in reference_cells():
        samples = []
        for fraction in (Fraction(0), Fraction(1, 4), Fraction(1, 2), Fraction(1)):
            t = float(fraction) * END
            actual, averaged = mean_state(vertices, faces, parallel, time=t)
            ideal, _ = mean_state(vertices, faces, parallel, period_fraction=fraction)
            if any(
                abs(b - a) > Fraction(1, 1 << 90)
                for a, b in (actual.cosine, actual.sine, ideal.cosine, ideal.sine)
            ):
                raise ArithmeticError("harmonic enclosure wider than 2^-90")

            def bounds(h):
                return {
                    "cosine": list(map(str, h.cosine)),
                    "sine": list(map(str, h.sine)),
                }

            samples.append(
                {
                    "period_fraction": str(fraction),
                    "physical_time_hex": t.hex(),
                    "physical_time_harmonic": bounds(actual),
                    "ideal_fraction_harmonic": bounds(ideal),
                    "volume": str(actual.volume),
                    "cell_average": averaged,
                    "centroid_point": point(centroid, t, parallel),
                }
            )
        rows.append(
            {
                "name": shape,
                "vertices": [list(map(str, p)) for p in vertices],
                "outward_faces": faces,
                "centroid": list(map(str, centroid)),
                "samples": samples,
            }
        )
    return {
        "schema": "openmhd-c02-analytic-reference-v1",
        "case": name,
        "parallel_velocity": parallel,
        "wavevector": K,
        "density": 1,
        "pressure": 0.1,
        "gamma": "5/3",
        "mu0": 1,
        "guide_strength": 1,
        "transverse_amplitude": 0.1,
        "period_binary64": END.hex(),
        "spatial_domain": "periodic unit cube in code units",
        "cells": rows,
    }
