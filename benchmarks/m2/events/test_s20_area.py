"""Independent rational controls for the positive transient-face exposure."""
import copy
from fractions import Fraction as F
import unittest

from s20_area import area_exposure, norm_interval, weighted_integral
from s20_reference import oracle, payload


class TransientAreaTests(unittest.TestCase):
    def test_affine_endpoint_factor_integrates_the_exact_polynomial_weight(self):
        # The odd moment vanishes and the integral of (1-z²)² is 16/15.
        for divisions in (1,3,32):
            lo,hi=weighted_integral(lambda z:(2+z/3,2+z/3),F(0),divisions)
            self.assertLessEqual(lo,F(32,15))
            self.assertLessEqual(F(32,15),hi)
            self.assertLess(hi-lo,F(1,10**106))

    def test_quadratic_curvature_enclosure_refines_around_exact_value(self):
        width=None
        for divisions in (8,16,32):
            lo,hi=weighted_integral(lambda z:(1+z*z,1+z*z),F(2),divisions)
            self.assertLessEqual(lo,F(128,105))
            self.assertLessEqual(F(128,105),hi)
            if width is not None:
                self.assertLess(hi-lo,width/3)
            width=hi-lo

    def test_vector_norm_interval_handles_sign_crossing_component(self):
        lo,hi=norm_interval((F(-1),F(2),F(0)),(F(2),F(0),F(0)),F(0),F(1))
        self.assertEqual(lo,2)
        self.assertGreaterEqual(hi*hi,5)
        self.assertLess(hi*hi-5,F(1,10**106))

    def test_foreign_literal_rejected_before_area_arithmetic(self):
        p=payload(9,0,[0,1,2],False)
        certificate=oracle(p)
        other=copy.deepcopy(p)
        other["sites"][0]["position"][0]=p["sites"][1]["position"][0]
        with self.assertRaisesRegex(ValueError,"original payload digest"):
            area_exposure(other,certificate)

    def test_changed_root_certificate_is_rejected_at_original_payload(self):
        p=payload(28,-1,[2,0,1],False)
        cert=oracle(p)
        cert["root_s_bounds"][0][0]="0"
        with self.assertRaisesRegex(ValueError,"original clipped face and root certificate"):
            area_exposure(p,cert)
