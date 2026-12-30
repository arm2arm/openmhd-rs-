import math
import unittest
from points import cic, dot, forces, impulse


class Points(unittest.TestCase):
    def test_spectral_signs(self):
        n = 6
        green = cic.Green(n)
        for k, stride in enumerate((n**2, n, 1)):
            phase = [math.tau*(i//stride % n)/n for i in range(n**3)]
            field = forces(green, [(1+math.cos(x)/4)/n**3 for x in phase])
            for j, row in enumerate(field):
                for x, g in zip(phase, row):
                    exact = math.tau*green.kernel[stride]*math.sin(x)/4 if j == k else 0.
                    self.assertLess(abs(g-exact), 1e-12)

    def test_signed_kicks(self):
        k, m = 0.125, 3.25
        q, a, b = [0.1, -0.5, 0.6], [0.02, 0.7, -0.1], [-0.3, 0.4, -0.5]
        g = [x+y for x, y in zip(a, b)]
        new = [x+k*y for x, y in zip(q, g)]
        work = 0.5*m*(dot(new, new)-dot(q, q))
        for v, left in ((q, True), (new, False)):
            total = sum(impulse(k, m, v, f, g, left) for f in (a, b))
            self.assertLess(abs(total-work), 1e-12)
        self.assertLess(abs(impulse(k, m, q, a, g, True)-impulse(k, m, new, a, g, False)), 1e-12)


if __name__ == "__main__":
    unittest.main()
