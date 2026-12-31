import cmath
import math
import unittest

from exterior import quadrature, stress, trapezoid


class Exterior(unittest.TestCase):
    def layer(self, width, sense):
        # A uniformly sampled displaced sheet, perturbed by a single mode.
        n = 20
        points = []
        for i in range(n):
            for j in range(n):
                x, y = width*i/n, width*j/n
                mass = 1+0.4*math.cos(math.tau*(i+sense*j)/n) if sense else 1
                points.append((x, y, mass/n**2))

        def projection(kx, ky, s):
            amp = sum(m*cmath.exp(-1j*(kx*x+ky*y)) for x, y, m in points)
            return amp*math.exp(-2*s), amp*math.exp(-4*s)

        return stress(width, projection)

    def test_wave(self):
        for width in (20, 40):
            s = math.sqrt(2)*math.tau/width
            for sense in (1, -1):
                expected = sense*0.2**2*(math.exp(-4*s)+math.exp(-8*s))/(2*s)
                for cut, v in self.layer(width, sense).items():
                    self.assertAlmostEqual(v, expected if width > int(cut) else 0, places=14)

    def test_uniform(self):
        for v in self.layer(40, 0).values():
            self.assertLess(abs(v), 1e-27)

    def test_cadence(self):
        q = [float(i)**3 for i in range(5)]
        r = quadrature(q, 1)
        self.assertEqual(r, dict(left=36, right=100, simpson=64))
        self.assertEqual(trapezoid(q, 1), 68)
        with self.assertRaises(ValueError):
            quadrature(q[:-1], 1)


if __name__ == "__main__":
    unittest.main()
