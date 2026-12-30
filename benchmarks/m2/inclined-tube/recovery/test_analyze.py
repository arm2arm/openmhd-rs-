"""Small independent controls for the frozen target reader."""
import unittest

from analyze import compare, ledger, read_log


class Reader(unittest.TestCase):
    def test_scoring(self):
        def row(e, a):
            return dict(t=1/16, energy=e, axial=a)
        cases = dict(drift=row(1., 0.), jump=row(.875, .75), local=row(.75, .125),
                     transverse=row(.75, .25), projected=row(1., .5))
        cases["global"] = row(.5, .5)
        printed = dict(energy=dict(estimate=.75, lower=.625, upper=.875),
                       axial=dict(estimate=.25, lower=.125, upper=.375))
        data = compare(cases, printed)
        self.assertEqual(data["improved_both"], ["local"])
        self.assertEqual(data["axial"]["inside"], ["local", "transverse"])
        cases["global"]["t"] = .1
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            compare(cases, printed)

    def test_ledger(self):
        frames = [dict(energy=.75, axial=.125, energy_changes=dict(face=-.125, recovery=-.125),
                       axial_changes=dict(face=.25, recovery=-.125))]
        fields = [[[.875, .25], [.875, .25], [.75, .5], [.5, .25], [.75, .125]]]
        out = ledger(frames, 1., fields)
        self.assertEqual(out["energy"]["screen_net"], 0.)
        self.assertEqual(out["energy"]["second"], .25)
        self.assertEqual(out["axial"]["screen_net"], -.375)
        self.assertEqual(out["axial"]["longitudinal"], .25)
        frames[0]["energy"] = .8
        with self.assertRaisesRegex(ValueError, "closure"):
            ledger(frames, 1., fields)

    def test_damage(self):
        def log(order=1, mismatch=0., residual=0., first=1.):
            numbers = [first, 0., 0.]+[1., 0., 0.]*6+[mismatch]+[0.]*4+[residual]
            return f"FROZEN_CURL_1 16 8 1e-22 .5\n{order} "+("a"*64+" ")*3+" ".join(map(str, numbers))
        stages = [([1., 0., 0.],)*3]
        self.assertEqual(read_log(log(), stages)[0]["null_modes"], 8)
        for text in (log(order=2), log(first=2.), log(mismatch=1e-9), log(residual=2e-9),
                     log(first=float("nan")), log()[:-4], log()+"\nextra"):
            with self.assertRaises(ValueError):
                read_log(text, stages)
