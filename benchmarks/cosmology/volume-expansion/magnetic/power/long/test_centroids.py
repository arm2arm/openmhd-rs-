import math
import unittest

from centroids import amplitude, planes


class Motion(unittest.TestCase):
    def test_boost(self):
        self.assertEqual(planes([.125]*6), [(.125, 0.)]*6)
        velocity = [.4, .5, -.8, -.2]
        for (c,s),(x,y) in zip(planes(velocity), planes([v+2. for v in velocity])):
            self.assertAlmostEqual(x, c+2., places=14)
            self.assertAlmostEqual(y, s, places=14)

    def test_harmonic(self):
        for n in (3,6):
            k = math.tau/n
            phase = [k*i+.15 for i in range(n)]
            w = list(map(math.sin, phase))
            c,s = zip(*planes(w))
            self.assertAlmostEqual(amplitude(c)/amplitude(w), math.cos(k/2)**2, places=14)
            for x,p in zip(s, phase):
                self.assertAlmostEqual(x, math.sin(k)*math.cos(p), places=14)


if __name__ == "__main__":
    unittest.main()
