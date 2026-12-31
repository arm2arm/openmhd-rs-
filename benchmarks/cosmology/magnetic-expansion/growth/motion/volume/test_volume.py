"""Independent controls for the recorded expanding-slab reader."""
import math
import unittest

import volume as v
from volume import m

SLABS = [(-.1, .2), (.2, .4), (.4, .9)]
MASS = [m.GAS*w for w in (.21, .22, .57)]
DM_X = [.02, .44, .951]


def model():
    return v.solve(SLABS, MASS, DM_X, 1/16)


def fixture(q):
    rows = [[x, y, *g, *c, *d, 0., 0.] for x, y, g, c, d in
            zip(MASS, DM_X, q["gg"], q["gd"], q["dg"], strict=True)]
    energy = [q["gas_energy"], q["cross_energy"]]
    return rows, energy


class Volume(unittest.TestCase):
    def test_shell_limits(self):
        for r in (2.8/16, 2.8/32):
            moment = 9*r*r/40
            p, h, j = v.kernel(0., r)
            self.assertAlmostEqual(p, math.tau*(r*31/140-1/6-moment/3), places=14)
            self.assertEqual((h, j), (0., 0.))
            p, h, _ = v.kernel(.5, r)
            self.assertAlmostEqual(p, math.tau*(1/12-moment/3), places=14)
            self.assertAlmostEqual(h, 0., places=14)
            for x in (.12, .29):
                p, h, j = v.kernel(x, r)
                for a, b in zip(v.kernel(1-x, r), (p, -h, j)):
                    self.assertAlmostEqual(a, b, places=14)

    def test_uniform(self):
        x = v.solve(SLABS, [.3, .2, .5], DM_X, 1/32)
        for g, p in x["gg"]+x["dg"]:
            self.assertLess(max(abs(g), abs(p)), 1.e-13)
        self.assertLess(abs(x["cross_energy"]), 1.e-14)

    def test_particle_impulse(self):
        q = model()
        dx = 1.e-6
        def at(z):
            return v.solve(SLABS, MASS, [*DM_X[:2], z], 1/16)["cross_energy"]
        lo, hi = at(DM_X[2]-dx), at(DM_X[2]+dx)
        self.assertAlmostEqual((lo-hi)/(2*dx), q["dg"][2][0]*m.DM/3, delta=1.e-11)
        # A nearby source below the middle of a slab pulls gas toward negative x.
        self.assertLess(v.solve(SLABS, MASS, [.25]*3, 1/16)["gd"][1][0], 0.)

    def test_moving_work(self):
        old = model()
        new = v.solve([(-.08, .21), (.21, .44), (.44, .92)],
                      [MASS[0]-.0001, MASS[1]+.0001, MASS[2]], [.01, .48, .932], 1/16)
        face_work = .00005*(.25*(old["phi"][0]-old["phi"][1])+
                            .27*(new["phi"][0]-new["phi"][1]))
        r = v.balance(old, new, .25, .27, face_work)
        self.assertGreater(min(abs(r[k]) for k in ("geometry", "transfer", "work")), 1.e-10)
        self.assertLess(abs(r["split_error"]), 1.e-14)
        with self.assertRaises(ValueError):
            v.balance(old, new, .25, .27, -face_work)

    def test_mismatch(self):
        q = model()
        rows, energy = fixture(q)
        self.assertLess(v.compare(q, rows, sum(energy), 0., energy)["net"], 1.e-12)
        for column in range(2, 8):
            bad = [row.copy() for row in rows]
            bad[0][column] += 1.e-8
            with self.assertRaises(ValueError):
                v.compare(q, bad, sum(energy), 0., energy)
        with self.assertRaises(ValueError):
            v.compare(q, rows, 0., 0., energy)

    def test_invalid_slab(self):
        for bad in ([(-.1, .22), *SLABS[1:]], [(.2, -.1), *SLABS[1:]]):
            with self.assertRaises(ValueError):
                v.solve(bad, MASS, DM_X, 1/16)
        with self.assertRaises(ValueError):
            v.solve(SLABS, MASS, [.02, .44, 1.], 1/16)


if __name__ == "__main__":
    unittest.main()
