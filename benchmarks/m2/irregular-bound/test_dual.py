"""Check the adjoint, sharpness on a toy problem, and joint dual derivative."""

import unittest

import numpy as np
from scipy.sparse import csr_matrix

from dual import Bound, relative_lower


class DualTests(unittest.TestCase):
    def setUp(self):
        random = np.random.default_rng(42)
        self.v = np.array([0.1, 0.3, 0.2, 0.4])
        self.maps = [csr_matrix(random.normal(size=(4, 12))) for _ in range(2)]
        self.target = random.normal(size=(4, 3))
        self.z = random.normal(size=(2, 4))
        self.problem = Bound(self.maps, self.v, self.target, [0.1, 0.4])

    def test_exact_weighted_transpose(self):
        left = sum((z*self.v) @ matrix @ self.target.ravel()
                   for matrix, z in zip(self.maps, self.z))
        right = np.sum(self.problem.transpose(self.z)*self.v[:, None]*self.target)
        self.assertAlmostEqual(left, right, delta=1e-12)

    def test_joint_dual_gradient(self):
        y = self.z.ravel()
        _, gradient = self.problem.objective(y)
        for e in np.eye(len(y)):
            plus = self.problem.objective(y + 1e-5*e)[0]
            minus = self.problem.objective(y - 1e-5*e)[0]
            self.assertAlmostEqual((plus-minus)/2e-5, gradient @ e, delta=1e-7)

    def test_known_sharp_floor(self):
        # The scalar operator selects x. Constant target 2 and RMS cap 1
        # attain the lower bound with x=1 at every cell.
        d = csr_matrix(np.eye(4).repeat(3, axis=1) * np.tile([1., 0., 0.], 4))
        toy = Bound([d], self.v, np.tile([2., 0., 0.], (4, 1)), [1.])
        direct, dual = toy.witnesses()
        self.assertAlmostEqual(toy.certificate(direct)["physical_l1_lower"], 1., delta=1e-12)
        self.assertLessEqual(toy.certificate(dual)["physical_l1_lower"], 1. + 1e-12)
        self.assertAlmostEqual(relative_lower(1., 2., 0.25), 1./3.)

    def test_uninformative_case(self):
        loose = Bound(self.maps, self.v, self.target, [1e4, 1e4])
        self.assertEqual(loose.certificate(self.z)["physical_l1_lower"], 0.)
        with self.assertRaises(ValueError):
            loose.certificate(np.zeros_like(self.z))


if __name__ == "__main__":
    unittest.main()
