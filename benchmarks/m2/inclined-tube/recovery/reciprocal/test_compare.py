"""Small signed and adversarial checks for reciprocal Figure 15 probes."""
import copy
from hashlib import sha256
import unittest

from compare import RULES, agree, effects, field_hashes, native_rates
from measure import native


class Crossed(unittest.TestCase):
    def test_effects(self):
        # DD = 3 + 2 - 7 + 4, DL = 3 + 2, LD = 3 - 7, LL = 3.
        result = effects(2., 5., -4., 3.)
        self.assertEqual(result, dict(total=-1., incoming=4., predictor=-5.,
                                      interaction=4., incoming_at_d=6., incoming_at_l=2.,
                                      predictor_at_d=-3., predictor_at_l=-7.))

    def test_hashes(self):
        # Two cells and distinct bytes for each field. Ignore both gauges.
        row = bytes(range(208))
        data = b"PAIRED_TUBE_1 1\n" + bytes(8) + row*2
        expected = {"d": sha256(row[80:104]*2).hexdigest(),
                    "l": sha256(row[160:184]*2).hexdigest()}
        self.assertEqual(field_hashes(data, 1, 0), expected)
        with self.assertRaisesRegex(ValueError, "short paired"):
            field_hashes(data[:-1], 1, 0)

    def test_opening(self):
        ref = dict(field_digest="a", rules={k: dict(hashes=dict(opening_flux=k)) for k in RULES})
        other = copy.deepcopy(ref)
        agree(ref, other)
        other["rules"]["jump"]["hashes"]["opening_flux"] = "local"
        with self.assertRaisesRegex(ValueError, "opening"):
            agree(ref, other)

    def test_anchor(self):
        row = ["drift", "a"*64, "b"*64, "0", "1e-14", "1e-15", "1e-15", "1e-13"]
        self.assertEqual(native(row, "drift", "a"*64, "drift")["final"], "b"*64)
        with self.assertRaisesRegex(ValueError, "Drift identity"):
            native(row, "drift", "c"*64, "drift")

    def test_correction(self):
        def sample(x):
            return dict(energy=x*x, axial=x, translation=x)
        args = (sample(1.), sample(.5), sample(.75))
        out = native_rates(*args, sample(.75), .25, 1e-6, 0.)
        self.assertEqual(out["axial"], dict(raw=-2., correction=1., native_net=-1.,
                                            native_minus_common=0.))
        with self.assertRaisesRegex(ValueError, "native discrepancy"):
            native_rates(*args, sample(.76), .25, 1e-6, .001)
