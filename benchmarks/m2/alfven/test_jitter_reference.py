"""Exact plane, surface, face-pair and harmonic controls for the C02 jitter reference."""
import copy
from fractions import Fraction as F
from itertools import product
from math import floor
import unittest
from unittest.mock import patch

import galaxy_geometry3_general_reference as geometry
from jitter_geometry import PeriodicCover, cycle
from jitter_reference import FacePairs, compare_original


def sites(n, *, jitter):
    result = {}
    for i, index in enumerate(product(range(n), repeat=3)):
        offsets = [((5*index[a] + 3*index[a-1] + 7*index[a-2] + a) % 13) - 6 for a in range(3)]
        result[f"{73:016x}{i:016x}"] = tuple((k + F(1, 2) + (F(v, 64) if jitter else 0))/n
                                              for k, v in zip(index, offsets))
    return result


class JitterCoverTests(unittest.TestCase):
    def test_occupancy_and_exact_coordinate_preconditions(self):
        points = sites(2, jitter=False)
        owners = list(points)
        with self.assertRaisesRegex(ValueError, "one generator"):
            PeriodicCover(2, dict(list(points.items())[1:]))
        points[owners[-1]] = (F(1, 8),) * 3
        with self.assertRaisesRegex(ValueError, "multiple generators"):
            PeriodicCover(2, points)
        for invalid in ((F(1, 3),)*3, (F(-1, 8),)*3):
            with self.assertRaisesRegex(ValueError, "exact dyadic"):
                PeriodicCover(2, {**points, owners[-1]: invalid})
        with self.assertRaisesRegex(ValueError, "power-of-two"):
            PeriodicCover(3, {})

    def test_integer_bin_search_matches_all_periodic_images_in_arbitrary_order(self):
        points = sites(4, jitter=True)
        cover = PeriodicCover(4, dict(reversed(list(points.items()))))
        other_order = PeriodicCover(4, points)
        images = list(product((-1, 0, 1), repeat=3))
        for owner, p in cover.sites.items():
            expected = {}
            for peer, q in cover.sites.items():
                for image in images:
                    if owner == peer and sum(k != 0 for k in image) <= 1:
                        continue
                    d = tuple(b-a+i*cover.width for a, b, i in zip(p, q, image))
                    h = sum(x*x for x in d)
                    if h <= cover.cutoff:
                        expected[peer, image] = (tuple(2*x for x in d), h)
            planes = cover.planes(owner)
            actual = {(s["other"], s["image"]): (s["n"], s["h"]) for s in planes[6:]}
            self.assertEqual(actual, expected)
            self.assertEqual(len(actual), len(planes)-6)
            self.assertEqual(planes, other_order.planes(owner))

    def test_exact_cutoff_keeps_diagonal_contacts_across_three_seams(self):
        points = sites(4, jitter=False)
        cover = PeriodicCover(4, points)
        owner, diagonal = min(points), max(points)
        p = next(p for p in cover.planes(owner) if (p["other"], p["image"]) == (diagonal, (-1,)*3))
        self.assertEqual(p["h"], cover.cutoff)
        self.assertEqual(cover.radius_squared, F(3, 64))
        faces, _ = cover.polygons(owner)
        self.assertEqual(len(faces), 6)
        self.assertNotIn((diagonal, (-1,)*3), faces)
        cover.radius_squared /= 2
        with self.assertRaisesRegex(ValueError, "exceeds"):
            cover.polygons(owner)

    def test_irregular_seam_cells_reproduce_exhaustive_exact_vertices_and_cycles(self):
        cover = PeriodicCover(4, sites(4, jitter=True))
        for owner in (min(cover.sites), max(cover.sites)):
            planes = geometry.constraints(owner, cover.sites, (cover.width,)*3, cover.winding)
            vertices, faces, _ = geometry.certified_surface(planes, cover.width, geometry.exact_vertices(planes))
            expected = {(p["other"], p["image"]): cycle([vertices[k] for k in loop]) for p, loop in faces}
            polygons, certified = cover.polygons(owner)
            self.assertEqual({k: cycle(v) for k, v in polygons.items()}, expected)
            kept = cover.planes(owner)
            recovered = []
            for indices in certified["vertex_support_triples"]:
                point = geometry.intersection(kept, indices)
                self.assertIsNotNone(point)
                numerator, denominator = point
                recovered.append(tuple(F(x, denominator*cover.width) for x in numerator))
            self.assertEqual(set(recovered), set(vertices))
            self.assertLess(len(kept), len(planes))

    def test_self_images_and_irregular_neighbours_close_in_the_same_chart(self):
        for n in (1, 2):
            cover = PeriodicCover(n, sites(n, jitter=n > 1))
            pairs = FacePairs()
            total = F(0)
            seen = 0
            for owner in sorted(cover.sites):
                _, volume, faces = cover.cell(owner)
                total += volume
                for key, sign, exact in faces:
                    pairs.add(key, sign, exact)
                    seen += 1
            self.assertEqual(total, 1)
            self.assertEqual(2*pairs.finish(), seen)
            if n == 1:
                self.assertEqual(seen, 6)
        key = ("left", "right", (-1, 0, 0))
        for wrong_sign, wrong_cycle in ((1, b"same"), (-1, b"changed")):
            pairs = FacePairs()
            pairs.add(key, 1, b"same")
            with self.assertRaisesRegex(ValueError, "opposed exact"):
                pairs.add(key, wrong_sign, wrong_cycle)
        pairs = FacePairs()
        pairs.add(key, 1, b"same")
        with self.assertRaisesRegex(ValueError, "unmatched"):
            pairs.finish()

    def test_original_comparison_accepts_cycle_rotation_and_rejects_physical_changes(self):
        cover = PeriodicCover(2, sites(2, jitter=True))
        row, _, _ = cover.cell(min(cover.sites))
        old = copy.deepcopy(row)
        v = old["polygons"][0][2]
        old["polygons"][0][2] = v[1:] + v[:1]
        compare_original(row, old)
        old["polygons"][0][2].reverse()
        with self.assertRaisesRegex(ValueError, "oriented polygons"):
            compare_original(row, old)
        old = copy.deepcopy(row)
        old["harmonic_bounds"][:2] = ["2", "2"]
        with self.assertRaisesRegex(ValueError, "harmonic enclosure"):
            compare_original(row, old)
        with self.assertRaisesRegex(ValueError, "identity"):
            compare_original(row, dict(row, id="another"))

    def test_support_proposals_follow_periodic_winding(self):
        shift = (F(5, 8), F(-1, 2), F(5, 16))
        for n in (1, 2):
            with self.subTest(n=n):
                points = sites(n, jitter=False)
                initial = PeriodicCover(n, points, previous_supports={})
                previous = {owner: initial.polygons(owner)[1]["support_identities"] for owner in points}
                if n == 1:
                    self.assertEqual({sign for triples in previous.values() for triple in triples
                                      for _, sign in triple}, {-1, 1})
                lifted = {owner: tuple(x + dx for x, dx in zip(point, shift))
                          for owner, point in points.items()}
                wrapped = {owner: tuple(x % 1 for x in point) for owner, point in lifted.items()}
                winding = {owner: tuple(map(floor, point)) for owner, point in lifted.items()}
                self.assertTrue(any(any(turns) for turns in winding.values()))
                reference = PeriodicCover(n, wrapped, original=points, winding=winding, translation=shift)
                continued = PeriodicCover(n, wrapped, original=points, winding=winding, translation=shift,
                                          previous_supports=previous)
                expected = {owner: reference.polygons(owner)[0] for owner in points}
                with patch.object(geometry, "exact_vertices", side_effect=AssertionError("unexpected fallback")):
                    for owner in points:
                        self.assertEqual(continued.polygons(owner)[0], expected[owner])

    def test_incomplete_support_proposal_rebuilds_at_the_current_sites(self):
        points = sites(2, jitter=False)
        owner = min(points)
        initial = PeriodicCover(2, points, previous_supports={})
        polygons, certificate = initial.polygons(owner)
        previous = {owner: certificate["support_identities"][:1]}
        x, y, z = points[owner]
        moved = {**points, owner: (x + F(1, 16), y - F(1, 32), z + F(1, 16))}
        expected = PeriodicCover(2, moved, original=points).polygons(owner)[0]
        self.assertNotEqual(polygons, expected)
        continued = PeriodicCover(2, moved, original=points, previous_supports=previous)
        with patch.object(geometry, "exact_vertices", wraps=geometry.exact_vertices) as rebuild:
            row, _, _ = continued.cell(owner)
            rebuild.assert_called_once()
        self.assertEqual(continued.polygons(owner)[0], expected)
        self.assertEqual(len(row["support_identities"]), len(row["vertex_support_triples"]))
        self.assertEqual(previous[owner], certificate["support_identities"][:1])
