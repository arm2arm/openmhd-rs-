"""Analytic controls for the common-volume comparison. No archive or solver needed."""
import math
import unittest

import fixed as f


class Fixed(unittest.TestCase):
    def test_periodic_overlap(self):
        # The layer from -1/4 to +1/4 straddles the seam. q climbs from 0 to 4.
        layers = [f.Layer(-.25, .5, 1., 3., 0., 0., 4.),
                  f.Layer(.25, .5, .5, 1., 0., 4., 0.)]
        result = f.project(layers, 4)
        self.assertEqual([u["rho"] for u in result["slabs"]], [2., 1., 1., 2.])
        self.assertEqual([u["q"] for u in result["slabs"]], [3., 3., 1., 1.])
        self.assertEqual(result["totals"]["momentum_left"], 2.25)
        self.assertEqual(result["totals"]["momentum_right"], .75)
        self.assertAlmostEqual(result["totals"]["kinetic"], 4.)
        self.assertEqual(f.project([u._replace(x=u.x+1) for u in layers], 4), result)
        dm = f.particles([.1, .2, .5, 1.05], [0.]*4)
        self.assertAlmostEqual(dm["minimum_spacing"], .05)
        self.assertAlmostEqual(dm["central_label_gap"], .85)

    def test_velocity_variance(self):
        # Each half contains equal lengths of opposite ramps with the same mean.
        ramps = [f.Layer(i/4, .25, .25, 2., 0., -1., 1.) if i % 2 == 0 else
                 f.Layer(i/4, .25, .25, 2., 0., 1., -1.) for i in range(4)]
        rest = [u._replace(left=0., right=0.) for u in ramps]
        delta = f.difference(f.project(ramps, 2), f.project(rest, 2))
        self.assertEqual(delta["totals"]["bulk"], 0.)
        self.assertAlmostEqual(delta["totals"]["unresolved"], 1/6)
        self.assertAlmostEqual(delta["totals"]["kinetic"], 1/6)
        self.assertEqual(delta["norms"]["pressure_l1"], 0.)
        # A piecewise constant mean change inside a slab contributes too.
        split = [u._replace(left=u.left, right=u.left) for u in ramps]
        self.assertEqual(f.project(split, 2)["totals"]["unresolved"], .5)

    def test_entropy_weighting(self):
        layers = [f.Layer(0., .25, .25, f.K0, 0., 0., 0.),
                  f.Layer(.25, .25, .75, 2*f.K0*3**f.GAMMA, math.log(2), 0., 0.),
                  f.Layer(.5, .5, .5, f.K0/2, -math.log(2), 0., 0.)]
        result = f.project(layers, 2)
        a, b = result["slabs"]
        self.assertAlmostEqual(a["log_k"], .75*math.log(2))
        self.assertAlmostEqual(b["log_k"], -math.log(2))
        self.assertAlmostEqual(result["totals"]["entropy"], .25*math.log(2))
        self.assertAlmostEqual(a["pressure"], f.K0*(1+2*3**f.GAMMA)/2)
        self.assertGreater(a["subslab_cold"], 0.)
        self.assertAlmostEqual(a["excess_native"], .25*f.K0*3**f.GAMMA/(f.GAMMA-1))
        self.assertLess(b["excess_native"], 0.)

    def test_matched_norms(self):
        base = [f.Layer(i/2, .5, f.MEAN/2, 1., 0., 0., 0.) for i in range(2)]
        other = [base[0]._replace(mass=.75*f.MEAN, pressure=2., log_k=1., left=f.SOUND, right=f.SOUND),
                 base[1]._replace(mass=.25*f.MEAN, pressure=.5, left=-f.SOUND, right=-f.SOUND)]
        diff = f.difference(f.project(other, 2), f.project(base, 2))
        norms = diff["norms"]
        self.assertAlmostEqual(norms["density_l1"], .5)
        self.assertAlmostEqual(norms["log_k_l1"], .625)
        self.assertAlmostEqual(norms["pressure_l1"], .75)
        self.assertAlmostEqual(norms["momentum_l1"], 1.)
        self.assertAlmostEqual(diff["totals"]["momentum"], .5*f.MEAN*f.SOUND)
        self.assertLess(diff["slabs"][1]["rho"], 0.)

    def test_archive_identity(self):
        job = dict(archived_sha256="0"*64, output_sha256="1"*64)
        case = dict(job, passed=True, steps=96, boundaries=97)
        f.verify_receipt(case, job, 96)
        for k, v in (("archived_sha256", "2"*64), ("output_sha256", "2"*64),
                     ("passed", False), ("steps", 48), ("boundaries", 96)):
            with self.subTest(key=k), self.assertRaises(ValueError):
                f.verify_receipt(dict(case, **{k: v}), job, 96)

    def test_invalid_geometry(self):
        a, b = [f.Layer(i/2, .5, .5, 1., 0., 0., 0.) for i in range(2)]
        for bad in (b._replace(h=0.), b._replace(x=.49), b._replace(x=.51),
                    b._replace(mass=-1.), b._replace(pressure=0.), b._replace(right=math.nan)):
            with self.subTest(layer=bad), self.assertRaises(ValueError):
                f.project([a, bad], 2)
        with self.assertRaises(ValueError):
            f.particles([0., .25, .24, .75], [0.]*4)
        with self.assertRaises(ValueError):
            f.difference(f.project([a, b], 2), f.project([a, b], 4))


if __name__ == "__main__":
    unittest.main()
