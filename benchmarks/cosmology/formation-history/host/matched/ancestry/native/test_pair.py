"""Controls on connected-pair accounting and ID-order displacement on the torus."""
import unittest
import numpy as np
from pair import coincident, displacement


class PairChecks(unittest.TestCase):
    def test_components(self):
        # Both partitions have a triple, but share only the pair {1, 2}.
        left = np.array([0, 0, 0, 3])
        right = np.array([0, 1, 1, 1])
        self.assertEqual(coincident(left, right),
                         dict(both=1, native_only=2, reference_only=2, shared_over_union=.2))
        field = np.arange(4)
        self.assertIsNone(coincident(field, field)["shared_over_union"])
        self.assertEqual(coincident(left, field)["shared_over_union"], 0.)

    def test_fields(self):
        left = np.array([[49., 0, 0, 1, 2, 0], [25., 0, 0, 1, 0, 2]])
        right = np.array([[1., 0, 0, 1, 2, 0], [25., 0, 0, 1, 0, 3]])
        stats = displacement(left, right)
        self.assertAlmostEqual(stats["comoving_mpc_h"]["rms"], 2**.5)
        self.assertEqual(stats["comoving_mpc_h"]["maximum"], 2.)
        self.assertEqual(stats["shifted_mpc_h"]["rms"], 24.)
        self.assertAlmostEqual(stats["canonical_km_s"]["rms"], .5**.5)
