"""Analytic controls for initial powers, transport and archive identity."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import material as m
import power as p


class Power(unittest.TestCase):
    def test_affine(self):
        # q and acceleration vary linearly from left to right. Integrate
        # their product using the exact interval moments through order two.
        mass, gl, gr = .125, -2., 4.
        left, right = mass*(2*gl+gr)/6, mass*(gl+2*gr)/6
        for boost in (0., -4., 8.):
            a, b = 1.+boost, -.5+boost
            q, f, power, cov = p.affine(a, b, left, right)
            exact = m.A0*mass*(a*gl+(a*(gr-gl)+gl*(b-a))/2+(b-a)*(gr-gl)/3)
            self.assertAlmostEqual(power, exact, delta=1e-14)
            self.assertAlmostEqual(cov, m.A0*mass*(b-a)*(gr-gl)/12, delta=1e-14)
            self.assertAlmostEqual(f, m.A0*mass*(gl+gr)/2, delta=1e-14)
            self.assertEqual(q, (a+b)/2)
        self.assertEqual(p.affine(1., 1., left, right)[3], 0.)
        self.assertEqual(p.affine(1., -1., .5, .5)[3], 0.)

    def test_split(self):
        # Deliberately separate the width, mean-velocity and source effects.
        smooth = (2., .875, -.125)
        sampled = (3., 1.75, .25, 2.5)
        material = (.75, 2.5, 1.5, -.375)
        row = p.power_split(.5, material, smooth, sampled)
        self.assertEqual(row["mean_velocity_change"], .625)
        self.assertEqual(row["uniform_minus_sampled_target"], -.25)
        self.assertEqual(row["covariance_minus_sampled"], -.625)
        self.assertEqual(row["sampled_minus_smooth_source"], .875)
        self.assertEqual(row["material_minus_smooth"], .625)
        self.assertEqual(row["material_minus_old_uniform"], .25)
        self.assertEqual(row["uniform_remainder"], 0.)
        with self.assertRaises(ValueError):
            p.power_split(.5, material, smooth, (3., 1.75, .125, 2.5))
        with self.assertRaises(ValueError):
            p.power_split(.5, (.5, *material[1:]), smooth, sampled)

    def test_flux(self):
        # Two faces contribute with different signs. Local mass rates are
        # one-sided and intentionally differ from the shared rates.
        values = dict(material_power=.375, old_uniform_power=.25, material_covariance=-.25,
                      uniform_remainder=0., mean_velocity_change=.375)
        args = ((-.25, .5), (1., 3.), (2., 2.), (.5, 1.), 1., .125)
        row = p.flux_split(*args, values)
        self.assertEqual(row["intercept_remainder"], -.25)
        self.assertEqual(row["accepted_minus_analytic"], .75)
        self.assertEqual(row["analytic_minus_local"], .125)
        self.assertEqual(row["local_remainder"], 0.)
        self.assertEqual(row["nominal_remainder"], .125)
        self.assertEqual(row["mismatch"], .875)
        with self.assertRaises(ValueError):
            p.flux_split(*args, dict(values, material_power=.5))

        def history(t):
            return dict(dt=t, rates=dict(flux=[-1.+4*t, .5-2*t]))
        self.assertEqual(p.intercept(history(.5), history(.125))["flux"], [-1., .5])
        with self.assertRaises(ValueError):
            p.intercept(history(.5), history(.5))
        with self.assertRaises(ValueError):
            p.intercept(history(.5), dict(dt=.25, rates=dict(flux=[1.])))

    def test_archive(self):
        with TemporaryDirectory() as root:
            data = b"one\n"
            path = Path(root)/"case.txt"
            path.write_bytes(data)
            self.assertEqual(p.pinned(path, sha256(data).hexdigest()), data)
            path.write_bytes(data+b"\n")
            with self.assertRaises(ValueError):
                p.pinned(path, sha256(data).hexdigest())
        # A hash-consistent swap under a second clock or grid must still fail.
        header = f"MATERIAL_V1 16 192 1 {m.EPS} {m.GAMMA} {m.K0}\n"
        rows = [f"INITIAL {i} "+"0 "*6 for i in range(16)]
        rows += ["STATE 0 .25 "+"0 "*6]
        rows += [f"GAS {i} "+"0 "*13 for i in range(16)]
        rows += [f"DM {i} "+"0 "*5 for i in range(16)]
        text = header+"\n".join(rows)
        self.assertEqual(len(p.seed(text, 16, 192)[1].gas), 16)
        for side, clock in ((16, 384), (32, 192)):
            with self.assertRaises(ValueError):
                p.seed(text, side, clock)

    def test_identity(self):
        a = ((0., 1.), (.5, .25))
        self.assertEqual(p.same(None, a, "fixed"), a)
        self.assertEqual(p.same(a, a, "material"), a)
        for changed in (a[::-1], a[:-1], (a[0], (.5, .25+1e-15))):
            with self.assertRaises(ValueError):
                p.same(a, changed, "material")
        rows = [dict(material_force=1., x=-.25), dict(material_force=-1., x=.5)]
        norms = dict(power=2., force=4.)
        report = p.summary(rows, norms)
        self.assertEqual(report["material_force"]["relative_l1"], .5)
        self.assertEqual(report["material_force"]["signed"], 0.)
        self.assertEqual(report["x"]["relative_l1"], .375)
        self.assertEqual(report["x"]["left_half"], -.25)
        self.assertEqual(report["x"]["signed_ppm"], 125000.)
        with self.assertRaises(ValueError):
            p.summary([], norms)
        with self.assertRaises(ValueError):
            p.summary(rows, dict(power=0., force=4.))


if __name__ == "__main__":
    unittest.main()
