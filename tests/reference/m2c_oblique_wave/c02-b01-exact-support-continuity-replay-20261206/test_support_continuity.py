"""Controls for current-coordinate certification of previous support triples."""
from fractions import Fraction as F
from itertools import product
from math import floor
import unittest

from jitter_geometry import PeriodicCover
from support_continuity import ContinuityCover


class SupportContinuityTests(unittest.TestCase):
    def setUp(self):
        centers = (F(1, 4), F(3, 4))
        self.points = {f"{73:016x}{i:016x}": point
                       for i, point in enumerate(product(centers, repeat=3))}
        old = ContinuityCover(2, self.points)
        self.seeds = {owner: old.certified_polygons(owner)[2] for owner in self.points}
        self.owner = next(iter(self.points))

    def test_exact_supports_follow_periodic_winding(self):
        shift = (F(3, 8), F(-1, 2), F(5, 16))
        lifted = {owner: tuple(x + dx for x, dx in zip(point, shift))
                  for owner, point in self.points.items()}
        wrapped = {owner: tuple(x % 1 for x in point) for owner, point in lifted.items()}
        winding = {owner: tuple(map(floor, point)) for owner, point in lifted.items()}
        self.assertTrue(any(any(turns) for turns in winding.values()))
        certified = PeriodicCover(2, wrapped, original=self.points, winding=winding, translation=shift)
        continued = ContinuityCover(2, wrapped, original=self.points, winding=winding, translation=shift,
                                    previous=self.seeds)
        for owner in wrapped:
            polygons, _, _, method = continued.certified_polygons(owner)
            self.assertEqual(method, "continued")
            self.assertEqual(polygons, certified.polygons(owner)[0])

    def test_incomplete_surface_falls_back_to_all_exact_vertices(self):
        oracle = PeriodicCover(2, self.points)
        candidate = ContinuityCover(2, self.points, previous={self.owner: self.seeds[self.owner][:1]})
        polygons, certificate, _, method = candidate.certified_polygons(self.owner)
        self.assertEqual(method, "fallback")
        self.assertEqual(certificate["vertices"], 8)
        self.assertEqual(polygons, oracle.polygons(self.owner)[0])

    def test_prior_supports_are_recomputed_at_changed_sites(self):
        moved = dict(self.points)
        x, y, z = moved[self.owner]
        moved[self.owner] = (x + F(1, 16), y - F(1, 32), z + F(1, 16))
        oracle = PeriodicCover(2, moved, original=self.points)
        continued = ContinuityCover(2, moved, original=self.points, previous=self.seeds)
        fallback = 0
        for owner in moved:
            polygons, _, _, method = continued.certified_polygons(owner)
            fallback += method == "fallback"
            self.assertEqual(polygons, oracle.polygons(owner)[0])
        self.assertGreater(fallback, 0)
        self.assertNotEqual(oracle.polygons(self.owner)[0], PeriodicCover(2, self.points).polygons(self.owner)[0])

    def test_opposed_self_images_keep_distinct_support_keys(self):
        points = {self.owner: (F(1, 2),) * 3}
        original = ContinuityCover(1, points)
        polygons, _, seeds, method = original.certified_polygons(self.owner)
        self.assertEqual(method, "cold")
        signs = {identity[1] for vertices in seeds for identity in vertices}
        self.assertEqual(signs, {-1, 1})
        continued = ContinuityCover(1, points, previous={self.owner: seeds})
        new, _, _, method = continued.certified_polygons(self.owner)
        self.assertEqual(method, "continued")
        self.assertEqual(new, polygons)
