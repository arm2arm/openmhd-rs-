import unittest
from unittest.mock import patch

import numpy as np
import m2b_periodic_geometry as geometry
import m2c_shared_face_spatial as spatial
from m2c_one_box import FLOW, SINGLE_TESSELLATION, epoch, reuse_epoch_ridges, shear_velocity


class EpochRidgeTests(unittest.TestCase):
    def test_geometry_profile_is_opt_in_and_rejects_unregistered_names(self):
        self.assertFalse(reuse_epoch_ridges({}))
        self.assertTrue(reuse_epoch_ridges({"geometry": SINGLE_TESSELLATION}))
        with self.assertRaises(ValueError):
            reuse_epoch_ridges({"geometry": "single-tessellation"})

    def test_single_tessellation_preserves_every_native_word_and_centroid_velocity(self):
        n = 4
        points = spatial.positions(n, "fresh-a")
        velocity = shear_velocity(points)
        mean = np.array([.3, -.2, .4])
        with patch.object(geometry, "Voronoi", wraps=geometry.Voronoi) as first, \
                patch.object(spatial, "Voronoi", wraps=spatial.Voronoi) as second:
            result = epoch(points, velocity, "deforming", n, "fresh-a", 3/8, reuse_ridges=True)
            self.assertEqual((first.call_count, second.call_count), (1, 0))
            old = epoch(points, velocity, "deforming", n, "fresh-a", 3/8)
            self.assertEqual((first.call_count, second.call_count), (2, 1))
        mesh, covariance, rates, cubic = result
        other, old_cov, old_rates, old_cubic = old
        self.assertFalse(cubic or old_cubic)
        self.assertEqual(mesh["periodic_padding"], 4)
        self.assertEqual(spatial.encode_fields(mesh, rates, mean, covariance),
                         spatial.encode_fields(other, old_rates, mean, old_cov))
        self.assertGreater(np.max(abs(rates - velocity)), 1e-4)

    def test_two_distinct_epochs_retain_their_own_periodic_face_images(self):
        n = 4
        points = spatial.positions(n, "original")
        velocity = shear_velocity(points)
        keys = []
        for t in (0., 1.):
            new, cov, rates, _ = epoch(points, velocity, "deforming", n, "original", t, reuse_ridges=True)
            old, other_cov, old_rates, _ = epoch(points, velocity, "deforming", n, "original", t)
            joined = np.column_stack((new["left"], new["right"], new["image"]))
            self.assertTrue(np.array_equal(joined, np.column_stack((old["left"], old["right"], old["image"]))))
            self.assertTrue(np.any(new["image"] != 0))
            self.assertTrue(np.array_equal(cov, other_cov))
            self.assertTrue(np.array_equal(rates, old_rates))
            keys.append(set(map(tuple, joined)))
        self.assertNotEqual(keys[0], keys[1])

    def test_cubic_shortcut_and_independent_final_reference_keep_their_geometry_routes(self):
        n = 4
        points = spatial.positions(n, "regular")
        with patch.object(geometry, "Voronoi", wraps=geometry.Voronoi) as first, \
                patch.object(spatial, "Voronoi", wraps=spatial.Voronoi) as second:
            mesh, _, rates, cubic = epoch(points, np.tile(FLOW, (len(points), 1)), "comoving", n, "regular", 1., reuse_ridges=True)
            self.assertTrue(cubic)
            self.assertTrue(np.array_equal(rates, np.tile(FLOW, (len(points), 1))))
            self.assertEqual((first.call_count, second.call_count), (0, 0))
            points = spatial.positions(n, "fresh-b")
            mesh, cov, _, _ = epoch(points, shear_velocity(points), "deforming", n, "fresh-b", .5, reuse_ridges=True)
            reference_cov, field, _, _ = spatial.volume_reference(mesh, n, "fresh-b", FLOW)
            self.assertEqual((first.call_count, second.call_count), (1, 1))
            self.assertTrue(np.array_equal(cov, reference_cov))
            self.assertTrue(np.isfinite(field).all())
