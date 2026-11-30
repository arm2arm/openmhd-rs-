import unittest

import numpy as np
from curl_error_split import projected_error


class CurlErrorSplitTests(unittest.TestCase):
    def test_equal_and_opposite_errors_cancel_in_full_field(self):
        w=np.array([.25,.75]);ref=np.array([[1.,0.,0.],[0.,2.,0.]])
        e=np.array([[1.,0.,0.],[0.,0.,.5]])
        r=projected_error(w,ref,ref.copy(),ref+e,-e)
        self.assertEqual(r["relative_l1"]["total"],0.)
        self.assertGreater(r["relative_l1"]["spatial_curl"],0.)
        self.assertEqual(r["relative_l1"]["spatial_curl"],r["relative_l1"]["transported_potential"])
        terms=r["relative_squared_l2_terms"]
        self.assertLess(terms["cross"],0.)
        self.assertAlmostEqual(sum(terms.values()),0.,places=14)
        self.assertEqual(r["maximum_superposition_residual"],0.)

    def test_gain_and_weighted_shape_are_separate_observations(self):
        w=np.array([.25,.75]);ref=np.array([[1.,0.,0.],[1.,0.,0.]])
        orth=np.array([[0.,2.,0.],[0.,0.,0.]])
        b=.5*ref+orth
        r=projected_error(w,ref,b,ref,b-ref)
        self.assertEqual(r["field_projection_gain"],.5)
        self.assertEqual(r["relative_l2_orthogonal_shape_error"],1.)
        self.assertEqual(r["magnetic_energy_over_reference"],1.25)
        self.assertEqual(r["relative_squared_l2_total"],1.25)

    def test_rejects_nonfinite_weights_and_zero_reference(self):
        field=np.ones((2,3));zero=np.zeros_like(field)
        with self.assertRaisesRegex(ValueError,"positive volume"):
            projected_error(np.array([1.,float("nan")]),field,field,field,zero)
        with self.assertRaisesRegex(ValueError,"nonzero analytic harmonic"):
            projected_error(np.ones(2),zero,field,field,zero)
