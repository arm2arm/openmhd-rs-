import math
import unittest
from sources import cic, fields, binding


class Sources(unittest.TestCase):
    def setUp(self):
        self.green = cic.Green(6)

    def state(self, x):
        n = self.green.n
        wave = [(1+math.cos(math.tau*(i//n**2)/n)/4)/n**3 for i in range(n**3)]
        particle = cic.stencil([cic.hats(u, 0, n) for u in (x, 0.125, 0.2)], n)
        weights = {"gas": [(1., dict(enumerate(wave)))], "dm": [(0.5, particle)]}
        return weights, fields(self.green, weights)

    def test_self_cancels(self):
        x, y = self.state(0.95), self.state(0.01)
        self.assertGreater(abs(self.green.diagonal(x[0]["dm"])-self.green.diagonal(y[0]["dm"])), 1e-6)
        self.assertLess(abs(binding(self.green, x, y, 0.25, 0.5)["dm"]), 1e-12)
        for _, f in (x, y):
            self.assertLess(math.hypot(*f["dm"][1][0]), 1e-12)

    def test_known_external_mode(self):
        a, b = self.state(0.), self.state(0.5)
        expected = 0.25*self.green.kernel[36]
        self.assertLess(abs(binding(self.green, a, b, 1., 1.)["gas"]-expected), 1e-12)


if __name__ == "__main__":
    unittest.main()
