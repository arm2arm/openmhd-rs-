"""Analytic and symmetry controls for the cyclic consistent-mass pencil."""
import math
import unittest

from spectrum import bound


class Spectrum(unittest.TestCase):
    def bracket(self, mass, weights):
        result = bound(mass, weights)
        lo, hi = result["lower"], result["upper"]
        self.assertTrue(0 < lo < hi < math.inf)
        self.assertLessEqual(hi-lo, 1e-10*lo)
        self.assertGreater(result["iterations"], 0)
        self.assertTrue(0 <= result["residual"] <= 1e-10)
        return lo, hi

    def test_uniform(self):
        # The alternating Fourier mode has M eigenvalue m/3 and K eigenvalue 4w.
        for n, m, w in ((4, 2., 3.), (6, .25, 1.), (16, 1e308, 1e308), (64, 1e-280, 2e-280)):
            with self.subTest(n=n):
                lo, hi = self.bracket([m]*n, [w]*n)
                self.assertLessEqual(lo, 12*(w/m))
                self.assertGreaterEqual(hi, 12*(w/m))

    def test_scaling(self):
        m, w = [3, 5, 2, 1, 7, 4], [8, 2, 5, 3, 7, 6]
        lo, hi = self.bracket(m, w)
        for a, b in ((7, 11), (1e-80, 1e80), (1e90, 1e-90)):
            scaled_lo, scaled_hi = self.bracket([a*x for x in m], [b*x for x in w])
            self.assertLessEqual(scaled_lo, hi*(b/a))
            self.assertGreaterEqual(scaled_hi, lo*(b/a))

    def test_periodic(self):
        m, w = [1, 2, 4, 8, 3, 6], [1, 2, 1, 1, 3, 1e5]
        lo, hi = self.bracket(m, w)
        for j in range(1, len(m)):
            a, b = self.bracket(m[j:]+m[:j], w[j:]+w[:j])
            self.assertLessEqual(a, hi)
            self.assertGreaterEqual(b, lo)

    def test_heterogeneous(self):
        # For q=(6,-5,3,-5), direct assembly gives Kq=(2464,-1320,176,-1320)
        # and Mq=(14/3,-5/2,1/3,-5/2). Strict positivity after conjugation
        # identifies the largest eigenvalue, including on repeated periods.
        for copies in (1, 2, 16):
            lo, hi = self.bracket([2, 1, 1, 2]*copies, [112, 11, 11, 112]*copies)
            self.assertLessEqual(lo, 528.)
            self.assertGreaterEqual(hi, 528.)

    def test_mirrored(self):
        # Two opposite active edges reduce to a 2×2 Gram matrix. The inverse
        # of the signed uniform mass has the following periodic Green function.
        for n in (16, 32, 64):
            r = 2-math.sqrt(3.)

            def g(i):
                return math.sqrt(3.)*(r**i+r**(n-i))/(1-r**n)

            k = n//2
            exact = 2*(g(0)+g(1))+g(k-1)+2*g(k)+g(k+1)
            # Restoring the remaining positive springs raises λ by at most
            # the uniform λ for that perturbation. The two modes nearly tie.
            eps = 1e-14
            weights = [eps]*n
            weights[-1] = weights[k-1] = 1.
            lo, hi = self.bracket([1.]*n, weights)
            self.assertLessEqual(lo, exact+12*eps)
            self.assertGreaterEqual(hi, exact)

    def test_invalid(self):
        for n, k in ((0, 0), (2, 2), (5, 5), (4, 6)):
            with self.assertRaises(ValueError):
                bound([1.]*n, [1.]*k)
        for bad in (0., -1., math.nan, math.inf, True):
            for m, w in ((bad, 1.), (1., bad)):
                with self.assertRaises(ValueError):
                    bound([1., 1., 1., m], [1., 1., 1., w])


if __name__ == "__main__":
    unittest.main()
