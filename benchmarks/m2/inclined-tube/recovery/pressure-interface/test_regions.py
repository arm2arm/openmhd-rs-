"""Known axial sum and periodic grid membership for the archived illustration."""
import math
import unittest

from regions import parts, radii


class Check(unittest.TestCase):
    def test_components(self):
        field = [(1., 0., 0.), (0., 0., 1.), (1., .5, .5), (-1., 0., 0.)]
        scale = 1/(8*math.sqrt(5))
        self.assertEqual(parts(field, [[0, 3], [1], [2], []], 4), [2*scale, 2*scale, 0., 0.])
        for bad in ([[0], [1], [2], [2]], [[0], [1], [2], []]):
            with self.assertRaises(ValueError):
                parts(field, bad, 4)

    def test_periodic(self):
        for n in (16, 32):
            for t in (32, 48, 64):
                direct = [[], [], [], []]
                for i in range(2*n**3):
                    z, tail = divmod(i, n*n)
                    y, x = divmod(tail, n)
                    u = ((4*x+2*z+3)*(256//n)-2*t) % 1024
                    v = ((2*y+1)*(512//n)-t) % 1024
                    q = 4*min(u, 1024-u)**2 + 5*min(v, 1024-v)**2
                    band = sum(q*80**2 >= 5*1024**2*c*c for c in (5, 19, 29))
                    direct[band].append(i)
                self.assertEqual(radii(n, t), direct)
