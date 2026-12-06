"""Direct controls for the independent fixed-mesh C02 initialization comparison."""
from fractions import Fraction as F
import gzip
import hashlib
import json
import math
from pathlib import Path
import tarfile
import unittest

from fixed_mesh import build_catalog
from fourier_cell import UNIT, outward_ratio, simplex_average
from initial_geometry import JitterGeometry, catalog_points, cell_row, harmonic, regular_cell
from native_case import verify_catalog
from oblique_wave import K, point, primitive
from review_initial import LOCAL_LIMIT, cycle_error, field_values, opposed_faces


def g02_buffers():
    inputs = (Path("g02-input.json"), Path("g02-reference.json.gz"))
    if all(path.is_file() for path in inputs):
        original, measured = inputs[0].read_bytes(), gzip.decompress(inputs[1].read_bytes())
    else:
        root = Path(__file__).resolve().parents[3]
        path = root / "docs/galaxy/results/m2a_general_20261125/repaired-general-jitter8.tar.gz"
        with tarfile.open(path) as tar:
            original, measured = (tar.extractfile("bodies/" + key).read() for key in (
                "c59a4f6e83f7ab481f8899f66bb44ccbe4501c695d92281333bf966cb83524f7",
                "ec5ea7a72fcfc0f113a08723bcef22960d99ba9b7e1279df8420081ba6cec251"))
    return original, measured


class InitialWaveTests(unittest.TestCase):
    def test_outward_rounding_of_unreduced_ratios_at_grid_boundaries(self):
        scale = 1 << 8192
        for grid_point in (-UNIT, -1, 0, 1, UNIT):
            for offset in (-1, 0, 1):
                numerator = grid_point * scale + offset
                denominator = UNIT * scale
                units = F(numerator, denominator) * UNIT
                self.assertEqual(outward_ratio(numerator, denominator, False), F(math.floor(units), UNIT))
                self.assertEqual(outward_ratio(numerator, denominator, True), F(math.ceil(units), UNIT))

    def test_fixed_point_simplex_agrees_with_the_independent_rational_series(self):
        for values in ((F(0),) * 4, (F(1, 8),) * 4, (F(-3, 8), F(0), F(1, 13), F(1, 4)),
                       (F(91, 587), F(-131, 263), F(433, 439), F(17, 113))):
            fast = harmonic(values)
            cos, sin = simplex_average(values)
            for i, slow in ((0, cos), (2, sin)):
                self.assertLessEqual(max(fast[i], slow[0]), min(fast[i + 1], slow[1]))
                self.assertLessEqual(fast[i + 1] - fast[i], F(1, 1 << 94))
            self.assertEqual(fast, harmonic(tuple(1 + t for t in values)))

    def test_regular_cell_averages_match_the_separable_sinc_factors(self):
        x = F(15, 16), F(5, 16), F(1, 16)
        owner = f"{73:016x}{(7*8+2)*8:016x}"
        cell = regular_cell(owner, x, 8)
        self.assertEqual(cell["volume"], 1/512)
        self.assertEqual(cell["centroid_offset"], [0., 0., 0.])
        self.assertEqual(len(cell["polygons"]), 6)
        attenuation = math.prod(math.sin(math.pi*k/8)/(math.pi*k/8) for k in K)
        theta = math.tau * sum(k*t for k, t in zip(K, x))
        bounds = list(map(F, cell["harmonic_bounds"]))
        for i, analytic in ((0, attenuation*math.cos(theta)), (2, attenuation*math.sin(theta))):
            self.assertAlmostEqual(float((bounds[i]+bounds[i+1])/2), analytic, places=14)

    def test_signed_rational_tetrahedral_moments_and_phase_bounds(self):
        a = [F(-1, 7), F(-1, 11), F(-1, 13)]
        b = [F(2, 7), a[1], a[2]]
        c = [a[0], F(4, 11), a[2]]
        d = [a[0], a[1], F(5, 13)]
        cycles = {(str(index), (0, 0, 0)): cycle for index, cycle in
                  enumerate(([a, c, b], [a, b, d], [a, d, c], [b, c, d]))}
        position = (F(15, 16), F(1, 16), F(3, 16))
        row, volume, centroid = cell_row("owner", position, cycles)
        self.assertEqual(volume, F(15, 1001))
        self.assertEqual(centroid, (F(-1, 28), F(1, 44), F(1, 26)))

        turns = tuple(sum(k * (x + y) for k, x, y in zip(K, position, vertex))
                      for vertex in (a, b, c, d))
        expected = simplex_average(turns)
        bounds = tuple(map(F, row["harmonic_bounds"]))
        for index, (lower, upper) in enumerate(expected):
            self.assertLessEqual(max(bounds[2 * index], lower), min(bounds[2 * index + 1], upper))

        cycles["0", (0, 0, 0)] = [a, b, c]
        with self.assertRaisesRegex(ValueError, "inward reference face"):
            cell_row("owner", position, cycles)

    def test_archived_jitter_cell_replays_and_rejects_a_singular_support(self):
        original, measured = g02_buffers()
        data = build_catalog(8, "jitter", original)
        geom = JitterGeometry(catalog_points(data, 8), original, json.loads(measured))
        owner = next(iter(geom.points))
        cell = geom.cell(owner)
        cert = geom.cells[owner]["certificate"]
        self.assertEqual(len(cell["polygons"]), cert["faces"])
        self.assertEqual(len(cell["harmonic_bounds"]), 4)
        cert["vertex_support_triples"][0] = [0, 0, 0]
        with self.assertRaisesRegex(ValueError, "singular G02 vertex"):
            geom.cell(owner)

    def test_point_momentum_fails_volume_average_check(self):
        x = (F(1, 16), F(3, 16), F(7, 16))
        cell = regular_cell(f"{73:016x}{11:016x}", x, 8)
        bounds = list(map(F, cell["harmonic_bounds"]))
        state = primitive(float(sum(bounds[:2])/2), float(sum(bounds[2:])/2), 0)
        at_centroid = point(x, 0., 0)
        v = cell["volume"]
        q = [v*z for z in (1., *state["velocity"], state["energy_density"])]
        b = state["magnetic"]
        p = (5/3 - 1) * (q[4]/v - .5*(sum(z*z for z in state["velocity"]) + sum(z*z for z in b)))
        values = [*map(float, x), 0., 0., 0., v, *q, *at_centroid["potential"], 0., *b, 1., p,
                  *q, *b, *at_centroid["potential"], 0., 0., 0.]
        errors, *_ = field_values(values, cell, 0)
        self.assertLessEqual(max(errors.values()), LOCAL_LIMIT)
        values[8:11] = [v*u for u in at_centroid["velocity"]]
        with self.assertRaisesRegex(ValueError, "conserved_per_volume"):
            field_values(values, cell, 0)

    def test_polygon_rotation_is_allowed_with_opposed_reciprocal_incidences(self):
        poly = [(0., 0., 0.), (1., 0., 0.), (1., 1., 0.), (0., 1., 0.)]
        self.assertEqual(cycle_error(poly[2:]+poly[:2], poly), 0.)
        self.assertGreater(cycle_error(poly[::-1], poly), LOCAL_LIMIT)
        left = ("A", "B", (1, 0, 0), 1)
        right = ("B", "A", (-1, 0, 0), -1)
        opposed_faces({0: [left, right]}, 1)
        for bad in (left, ("B", "A", (1, 0, 0), -1), ("B", "A", (-1, 0, 0), 1)):
            with self.assertRaisesRegex(ValueError, "opposed"):
                opposed_faces({0: [left, bad]}, 1)

    def test_catalog_receipt_rejects_changed_bytes_and_a_different_role(self):
        raw = build_catalog(8, "regular")
        make_hash = lambda body: hashlib.sha256(body).hexdigest()
        h = make_hash(raw)
        receipt = json.dumps(dict(schema="m2c-fixed-wave-generators-v1", n=8, mesh="regular", owners=512,
                                  catalog_sha256=h, catalog_bytes=len(raw))).encode()
        case = dict(n=8, mesh="regular", wave="travelling", catalog_sha256=h, catalog_receipt_sha256=make_hash(receipt),
                    args=["initial", "travelling", "catalog.txt", "4"])
        verify_catalog(case, raw, receipt)
        with self.assertRaisesRegex(ValueError, "differs"):
            verify_catalog(case, raw.replace(b"0.0625", b"0.0624", 1), receipt)
        with self.assertRaisesRegex(ValueError, "receipt digest"):
            verify_catalog(case, raw, receipt+b"\n")
        with self.assertRaisesRegex(ValueError, "initial-only"):
            verify_catalog(dict(case, args=["evolve", "travelling", "catalog.txt", "4"]), raw, receipt)
