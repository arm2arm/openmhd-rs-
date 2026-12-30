"""Check grid identity and independent comparisons to Drift and Jump."""
import unittest

from compare32 import compare
from analyze import read_log


class Transfer(unittest.TestCase):
    def test_header(self):
        numbers = [1., 0., 0.]*7 + [0.]*6
        text = "FROZEN_CURL_1 32 8 1e-22 .5\n1 " + ("c"*64+" ")*3 + " ".join(map(str, numbers))
        stages = [([1., 0., 0.],)*3]
        self.assertEqual(read_log(text, stages, 32)[0]["null_modes"], 8)
        with self.assertRaisesRegex(ValueError, "symbol header"):
            read_log(text, stages)
        with self.assertRaisesRegex(ValueError, "symbol header"):
            read_log(text.replace("32 8", "16 8"), stages, 32)

    def test_gaps(self):
        def row(e, a, t):
            return dict(t=1/16, energy=e, axial=a, translation=t)
        cases = dict(drift=row(1., 0., .125), jump=row(.75, .75, .5),
                     local=row(.875, .125, .25))
        printed = dict(energy=dict(estimate=.75, lower=.625, upper=.875),
                       axial=dict(estimate=.25, lower=.125, upper=.375))
        data = compare(cases, printed)
        self.assertTrue(data["versus_drift"]["both"])
        self.assertFalse(data["versus_jump"]["both"])
        self.assertEqual(data["versus_jump"]["gap_change"], dict(energy=.125, axial=-.375))
        self.assertEqual(data["versus_drift"]["translation_ratio"], 2.)
        self.assertEqual(data["versus_jump"]["translation_change"], -.25)
        self.assertEqual(data["axial"]["inside"], ["local"])
        self.assertEqual(data["energy"]["by_gap"], ["jump", "local", "drift"])
        cases["jump"]["translation"] = 0.
        with self.assertRaisesRegex(ValueError, "translation"):
            compare(cases, printed)
