"""Individual public controls. Keep the output free of spectral inputs."""
import math
import unittest

import compare
from reference import (HE, H0, KB, MP, NH, X, age, balance, radiation, state)


class Check(unittest.TestCase):
    def test_clock(self):
        for j in range(11):
            a = 10**(-j/8)
            h = a*1e-5
            derivative = (age(a+h)-age(a-h))/(2*h)
            self.assertLess(abs(derivative*a*H0*math.sqrt(.3/a**3+.7)-1), 1e-9)
        for q, factor in ((1., 1e-5), (.875, 10**-2.5), (.75, 1.), (.5, 4.),
                          (.375, 2.), (.25, 1.), (.125, 10**-.5), (0., .1)):
            self.assertTrue(all(abs(v/w-factor) < 1e-13
                                for v, w in zip(radiation(q, True), radiation(.75, True))))
        with self.assertRaises(ValueError):
            radiation(1.25, True)

    def test_charge(self):
        dark = radiation(1.25, False)
        ion = state(NH, dark, temperature=10)
        self.assertEqual(ion[2:], (0., 1., 0., 1., 0., 0.))
        self.assertLess(abs(ion[0]*MP/(1.5*KB*X*10*(1+HE))-1), 1e-13)
        self.assertEqual(balance(NH, 1.25, dark, ion), (0., 0., 0.))
        lit = radiation(.5, True)
        fixed = state(NH, lit, temperature=20000)
        actual = state(NH, lit, u=fixed[0])
        self.assertLess(abs(actual[1]/20000-1), 1e-12)
        self.assertLess(abs(actual[2]-actual[4]-HE*(actual[6]+2*actual[7])), 1e-12)
        # With one absorber the exact per-mass conversion is n_H/rho * 1e-7.
        source = (0., 0., 0., 1., 0., 0.)
        photo = balance(NH, .5, source, ion)[1]
        self.assertLess(abs(photo*MP*1e7/X-1), 1e-12)

    def test_reader(self):
        sample = dict(q=1., **{k: 1. for k in compare.NAMES})
        self.assertEqual(compare.errors([sample], [sample])["state"], 0.)
        changed = dict(sample, heiii=.999, cmb=.998)
        error = compare.errors([changed], [sample])
        self.assertAlmostEqual(error["state"], .001)
        self.assertAlmostEqual(error["integral"], .002)
        with self.assertRaises(ValueError):
            compare.errors([sample], [dict(sample, q=.75)])
        with self.assertRaises(ValueError):
            compare.read("end 8192", 8192)
        with self.assertRaises(ValueError):
            compare.audit([sample]*41, "test")
