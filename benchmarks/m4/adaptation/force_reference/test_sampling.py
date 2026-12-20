"""Independent translated-weight and symmetry controls for sampling.py."""
import unittest

import numpy as np

from reference import TAU, half_modes, particle_cic
from sampling import RULES, SHIFTS, average, fields, particle_rows


class Lattice(unittest.TestCase):
    def setUp(self):
        self.x = np.array([[0., .98, .5], [1., -.02, .5], [.3125, .375, .4375],
                           [.125, .35, .875]])
        self.k = half_modes(6)

    def test_explicit_deposit_for_shifted_periodic_boundaries(self):
        for n in (6, 7):
            nodes = np.indices((n,)*3)[::-1].reshape(3, -1).T/n
            for shift in (np.array([.25, 0., .5])/n, np.array([-.75, .6, .125])/n):
                expected = particle_cic(self.x-shift, n)@np.exp(1j*TAU*((nodes+shift)@self.k.T))
                expected /= np.prod(np.sinc(self.k/n)**2, axis=1)
                actual = particle_rows(self.x, n, self.k, shift)
                np.testing.assert_allclose(actual, expected, rtol=0., atol=1e-12)
                np.testing.assert_allclose(actual[0], actual[1], rtol=0., atol=1e-12)

    def test_shift_classes_and_double_resolution(self):
        n = 6
        cache = {s: particle_rows(self.x, n, self.k, np.array(s)/(4*n)) for s in SHIFTS}
        for s in SHIFTS:
            for rule in RULES:
                rows = average(cache, s, rule)
                for step in RULES[rule]:
                    t = tuple((a+b) % 4 for a, b in zip(s, step, strict=True))
                    np.testing.assert_allclose(rows, average(cache, t, rule), rtol=0., atol=1e-12)
            fine = particle_rows(self.x, 2*n, self.k, np.array(s)/(4*n))
            np.testing.assert_allclose(average(cache, s, "eight"), fine, rtol=0., atol=1e-12)
        self.assertGreater(np.max(np.abs(average(cache, s, "two")-fine)), .01)

    def test_common_translation_leaves_fields_invariant(self):
        shift = np.array([-.15, .55, .4])
        mass = np.array([1., 2., 1., 3.])
        a = particle_rows(self.x, 6, self.k, np.zeros(3))
        b = particle_rows(self.x+shift, 6, self.k, shift)
        diff = np.exp(1j*TAU*(self.k@shift))
        np.testing.assert_allclose(b, a*diff, rtol=0., atol=1e-12)
        force, energy = fields(self.k, a, mass, 2)
        moved, binding = fields(self.k, b, mass, 2)
        np.testing.assert_allclose(force, moved, rtol=0., atol=1e-12)
        self.assertAlmostEqual(energy, binding, delta=1e-12)


if __name__ == "__main__":
    unittest.main()
