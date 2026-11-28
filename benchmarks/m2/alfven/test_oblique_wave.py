import math
import unittest
from decimal import Decimal, localcontext
from fractions import Fraction as F

from fourier_cell import cell_average, dot, simplex_average, tau_interval
from oblique_wave import (
    AMPLITUDE,
    E1,
    E2,
    END,
    GUIDE,
    K,
    mean_state,
    phase_at_time,
    point,
)
from reference_case import reference_cells

# Independent decimal literal for the analytic test targets.
PI = Decimal(
    "3.141592653589793238462643383279502884197169399375105820974944592307816406286"
)
FACES = [
    (0, 4, 6, 2),
    (1, 3, 7, 5),
    (0, 1, 5, 4),
    (2, 6, 7, 3),
    (0, 2, 3, 1),
    (4, 5, 7, 6),
]


def box(width, center=(0, 0, 0)):
    return [
        tuple(
            F(center[j]) + (1 if i & (1 << j) else -1) * F(h) / 2
            for j, h in enumerate(width)
        )
        for i in range(8)
    ]


def derivative(function, x):
    h = 1 / 4096
    columns = [function(x + p * h) for p in (-2, -1, 1, 2)]
    return [(a - 8 * b + 8 * c - d) / (12 * h) for a, b, c, d in zip(*columns)]


def conservative(q):
    return [q["rho"], *q["velocity"], q["energy_density"], *q["magnetic"]]


def physical_flux(q, axis):
    v, b = q["velocity"], q["magnetic"]
    pressure = q["pressure"] + dot(b, b) / 2
    return [
        v[axis],
        *[
            v[j] * v[axis] + (pressure if axis == j else 0) - b[j] * b[axis]
            for j in range(3)
        ],
        (q["energy_density"] + pressure) * v[axis] - dot(v, b) * b[axis],
        *[v[axis] * b[j] - b[axis] * v[j] for j in range(3)],
    ]


class ObliqueWaveReferenceTests(unittest.TestCase):
    def test_pi_interval_and_zero_frequency_tetrahedron(self):
        lo, hi = tau_interval()
        self.assertLessEqual(lo, 2 * F(PI))
        self.assertGreaterEqual(hi, 2 * F(PI))
        self.assertLess(hi - lo, F(1, 2**124))
        self.assertEqual(simplex_average([0] * 4), ((1, 1), (0, 0)))

    def test_colliding_simplex_phases_match_exact_exponential_integral(self):
        # The fourth barycentric coordinate has density 3(1-x)^2.
        re, im = simplex_average([0, 0, 0, 1])
        with localcontext() as ctx:
            ctx.prec = 68
            for (lo, hi), value in [(re, 6 / (2 * PI) ** 2), (im, 3 / (2 * PI))]:
                self.assertLessEqual(lo, F(value))
                self.assertGreaterEqual(hi, F(value))
                self.assertLess(hi - lo, F(1, 2**90))
        self.assertEqual(simplex_average([5, 4, 4, 4]), (re, im))

    def test_oriented_box_matches_independent_three_axis_sinc(self):
        widths = [F(1, 4 * k) for k in K]
        answer = cell_average(box(widths), FACES, K)
        with localcontext() as ctx:
            ctx.prec = 68
            exact = F((2 * Decimal(2).sqrt() / PI) ** 3)
        self.assertEqual(answer.volume, math.prod(widths))
        self.assertTrue(answer.cosine[0] <= exact <= answer.cosine[1])
        self.assertTrue(answer.sine[0] <= 0 <= answer.sine[1])
        self.assertLess(answer.cosine[1] - answer.cosine[0], F(1, 2**90))
        self.assertLess(answer.sine[1] - answer.sine[0], F(1, 2**90))

    def test_periodic_cell_shift_face_rotation_and_open_boundary(self):
        h = [F(1, 8), F(1, 12), F(1, 15)]
        v = box(h, (F(7, 8), F(-1, 4), F(3, 2)))
        base = cell_average(v, FACES, K)
        shifted = [tuple(x + t for x, t in zip(p, (1, -2, 3))) for p in v]
        self.assertEqual(base, cell_average(shifted, FACES, K))
        rot = cell_average(v, [f[1:] + f[:1] for f in reversed(FACES)], K)
        for a, b in [(base.cosine, rot.cosine), (base.sine, rot.sine)]:
            self.assertLessEqual(max(a[0], b[0]), min(a[1], b[1]))
        with self.assertRaisesRegex(ValueError, "open"):
            cell_average(v, FACES[:-1], K)
        with self.assertRaisesRegex(ValueError, "inward"):
            cell_average(v, [FACES[0][::-1], *FACES[1:]], K)
        with self.assertRaises(ValueError):
            cell_average(v, [FACES[0], *FACES], K)
        twisted = v.copy()
        twisted[6] = (v[6][0] + F(1, 1024), *v[6][1:])
        with self.assertRaisesRegex(ValueError, "planar"):
            cell_average(twisted, FACES, K)

    def test_skew_tetrahedron_against_analytic_repeated_phase_values(self):
        vertices = [
            (0, 0, 0),
            (F(1, 2), F(-1, 4), 0),
            (F(3, 4), 0, F(-1, 4)),
            (1, 0, 0),
        ]
        faces = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]
        result = cell_average(vertices, faces, K)
        self.assertEqual(result.volume, F(1, 96))
        with localcontext() as ctx:
            ctx.prec = 68
            for (lo, hi), q in [
                (result.cosine, 6 / (2 * PI) ** 2),
                (result.sine, 3 / (2 * PI)),
            ]:
                self.assertTrue(lo <= F(q) <= hi)
                self.assertLess(hi - lo, F(1, 2**90))

    def test_mean_over_one_full_spatial_period_and_subcell_pressure(self):
        widths = (1, F(1, 6), F(1, 9))
        harmonic, state = mean_state(box(widths), FACES, 1, period_fraction=F(1, 4))
        self.assertTrue(harmonic.cosine[0] <= 0 <= harmonic.cosine[1])
        self.assertTrue(harmonic.sine[0] <= 0 <= harmonic.sine[1])
        for a, b in zip(state["magnetic"], GUIDE):
            self.assertAlmostEqual(a, b, places=15)
        self.assertAlmostEqual(
            state["pressure_from_cell_averages"], 0.1 + (2 / 3) * 0.1**2, places=14
        )
        self.assertEqual(state["conserved"][0], float(math.prod(widths)))

    def test_physical_clock_vs_symbolic_period_and_standing_mode(self):
        lo, hi = phase_at_time(F.from_float(END) / 4, 0)
        # The executable time is a rounded binary64 approximation to the
        # design time. Its certified normalized time can differ from 1/4.
        with localcontext() as ctx:
            ctx.prec = 68
            exact = F(Decimal.from_float(END) * Decimal(14).sqrt() / 4)
        self.assertTrue(lo <= exact <= hi)
        self.assertEqual(phase_at_time(END, 1), (0, 0))
        zero = (0.0, 0.0, 0.0)
        a = point(zero, 0.0, 0)
        q = point(zero, END / 4, 0)
        for k in range(3):
            self.assertAlmostEqual(a["magnetic"][k] - GUIDE[k], 0.1 * E2[k], places=14)
            self.assertAlmostEqual(q["magnetic"][k] - GUIDE[k], 0.1 * E1[k], places=14)
        self.assertEqual(point(zero, 0, 1), point(zero, END / 4, 1))
        with self.assertRaises(ValueError):
            mean_state([], [], 1, time=0, period_fraction=0)

    def test_oblique_curl_sign_divergence_and_quarter_period(self):
        x = [0.13, 0.38, 0.74]
        t = END / 5
        for parallel in (0, 1):
            q = point(x, t, parallel)
            deriv = []
            for axis in range(3):

                def fields(new, axis=axis, parallel=parallel):
                    y = x.copy()
                    y[axis] = new
                    r = point(y, t, parallel)
                    return [*r["potential"], *r["magnetic"]]

                deriv.append(derivative(fields, x[axis]))
            curl = [
                deriv[(k + 1) % 3][(k + 2) % 3] - deriv[(k + 2) % 3][(k + 1) % 3]
                for k in range(3)
            ]
            self.assertLess(
                max(abs(c - b + n) for c, b, n in zip(curl, q["magnetic"], GUIDE)), 2e-8
            )
            self.assertLess(abs(sum(deriv[j][3 + j] for j in range(3))), 2e-8)
            self.assertAlmostEqual(
                dot(q["magnetic"], q["magnetic"]), 1 + AMPLITUDE**2, places=14
            )

    def test_seam_box_and_skew_cell_have_separate_point_and_mean_observations(self):
        cells = reference_cells()
        self.assertEqual([c[0] for c in cells], ["seam-box", "skew-tetrahedron"])
        for shape, vertices, faces, centroid in cells:
            harmonic, mean = mean_state(vertices, faces, 0, time=0)
            sample = point(centroid, 0, 0)
            self.assertIn("mean_potential", mean)
            self.assertNotIn("potential", mean)
            self.assertIn("potential", sample)
            self.assertGreater(
                max(abs(a - b) for a, b in zip(mean["magnetic"], sample["magnetic"])),
                1e-4,
            )
            if shape == "seam-box":
                self.assertTrue(
                    min(p[0] for p in vertices) < 1 < max(p[0] for p in vertices)
                )
                self.assertEqual(harmonic.volume, F(15, 16384))
            else:
                # The three integer edges have determinant 13*115 - 67 + 3*20.
                self.assertEqual(harmonic.volume, F(1488, 6 * 64**3))

    def test_travelling_and_standing_conservative_mhd_residuals(self):
        x = [0.27, 0.41, 0.68]
        t = 0.37 * END
        for parallel in (0, 1):
            du = derivative(
                lambda time, parallel=parallel: conservative(point(x, time, parallel)),
                t,
            )
            div = [0.0] * 8
            for axis in range(3):

                def flux_at(new, axis=axis, parallel=parallel):
                    y = x.copy()
                    y[axis] = new
                    return physical_flux(point(y, t, parallel), axis)

                for j, value in enumerate(derivative(flux_at, x[axis])):
                    div[j] += value
            self.assertLess(max(abs(a + b) for a, b in zip(du, div)), 2e-8)
            if parallel == 0:
                self.assertGreater(max(abs(-a + b) for a, b in zip(du, div)), 0.1)
