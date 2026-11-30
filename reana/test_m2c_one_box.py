import math
import unittest

import numpy as np
from m2b_periodic_geometry import irregular
from m2c_one_box import COMPACT_DONOR, FLOW, centroid_rates, epoch, shear_velocity, transport_profile
from m2c_shared_face_spatial import positions, volume_reference


class OneBoxEvolutionTests(unittest.TestCase):
    def test_low_dissipation_point_has_an_explicit_transport_schema(self):
        self.assertEqual(
            transport_profile({"transport": "low-dissipation-point-v1"}),
            (["low-dissipation-point-v1"], "openmhd-f01-low-dissipation-point-v1",
             "openmhd-f01-low-dissipation-point-v1"),
        )
        with self.assertRaises(ValueError):
            transport_profile({"transport": "low-dissipation-point"})

    def test_blended_upwind_point_has_an_explicit_transport_schema(self):
        self.assertEqual(
            transport_profile({"transport": "blended-upwind-point-v1"}),
            (["blended-upwind-point-v1"], "openmhd-f01-blended-upwind-point-v1",
             "openmhd-f01-blended-upwind-point-v1"),
        )
        with self.assertRaises(ValueError):
            transport_profile({"transport": "blended-upwind-point"})

    def test_compact_upwind_point_has_an_explicit_transport_schema(self):
        self.assertEqual(
            transport_profile({"transport": "compact-upwind-point-v1"}),
            (["compact-upwind-point-v1"], "openmhd-f01-compact-upwind-point-v1",
             "openmhd-f01-compact-upwind-point-v1"),
        )
        with self.assertRaises(ValueError):
            transport_profile({"transport": "compact-upwind-point"})

    def test_quadratic_face_uses_distinct_report_and_native_schemas(self):
        self.assertEqual(
            transport_profile({"transport": "quadratic-face-v1"}),
            (["quadratic-face-v1"], "openmhd-f01-quadratic-face-v1", "openmhd-f01-quadratic-face-v1"),
        )
        with self.assertRaises(ValueError):
            transport_profile({"transport": "quadratic-face"})

    def test_compact_donor_requires_explicit_selection_and_distinct_native_output(self):
        original = transport_profile({})
        compact = transport_profile({"transport": COMPACT_DONOR})
        self.assertEqual(original, ([], "openmhd-f01-heun-v1", "openmhd-f01-evolution-v1"))
        self.assertEqual(compact, ([COMPACT_DONOR], "openmhd-f01-compact-donor-v1",
                                   "openmhd-f01-compact-donor-pilot-v1"))
        for unknown in (None, "", "compact", False):
            with self.subTest(unknown=unknown), self.assertRaisesRegex(ValueError, "unknown one-box transport"):
                transport_profile({"transport": unknown})

    def test_periodic_shear_is_transverse_in_three_directions_and_preserves_periods(self):
        pts = positions(8, "fresh-b")
        rates = shear_velocity(pts)
        for j in range(3):
            moved = pts.copy()
            moved[:,j] += 1/8
            self.assertTrue(np.array_equal(shear_velocity(moved)[:,j],rates[:,j]))
            self.assertGreater(np.max(abs(shear_velocity(moved)-rates)),0.002)
        self.assertLess(np.max(abs(shear_velocity(pts+[3,-2,7])-rates)),2e-15)
        probe = np.array([[1-1/64, 0.25, 0.5]])
        self.assertGreater((probe+shear_velocity(probe))[0,0],1.)

    def test_cubic_reference_measures_independent_box_average_after_one_crossing(self):
        n = 8
        pts = positions(n,"regular")
        mesh,cov,_,cubic = epoch(pts,np.zeros_like(pts),"fixed",n,"regular",0.)
        self.assertTrue(cubic)
        check_cov,field,bound,gap = volume_reference(mesh,n,"regular",FLOW)
        np.testing.assert_array_equal(cov,check_cov)
        self.assertEqual((bound,gap),(0.,0.))
        angles = math.tau*(pts-FLOW)
        sin,cos = np.sin(angles),np.cos(angles)
        sinc = math.sin(math.pi/n)/(math.pi/n)
        expected = np.column_stack([math.tau*sinc**2*sin[:,i]*(cos[:,(i+1)%3]-cos[:,(i+2)%3])
                                    for i in range(3)])
        np.testing.assert_allclose(field,expected,rtol=0,atol=4e-15)
        self.assertGreater(np.max(abs(field-volume_reference(mesh,n,"regular")[1])),1.)

    def test_irregular_centroid_velocity_from_faces_matches_rebuilt_volume_centroids(self):
        n, t, h = 4, 0.375, 2.**-14
        pts = positions(n,"original")
        w = shear_velocity(pts)
        _,_,rates,cubic = epoch(pts,w,"deforming",n,"original",t)
        self.assertFalse(cubic)
        lo, hi = (irregular(n,pts+(t+dt)*w,padding=4)["cell"] for dt in (-h,h))
        np.testing.assert_allclose(rates,(hi-lo)/(2*h),rtol=0,atol=2e-7)
        self.assertGreater(np.max(abs(rates-w)),1e-4)

    def test_uniform_velocity_boost_is_recovered_on_every_irregular_cell(self):
        pts = positions(4,"fresh-a")
        w = shear_velocity(pts)
        mesh,cov,rates,_=epoch(pts,w,"deforming",4,"fresh-a",1/4)
        boost = np.array([2.,-1.,0.5])
        np.testing.assert_allclose(centroid_rates(mesh,cov,w+boost),rates+boost,rtol=0,atol=1e-12)

    def test_translated_irregular_integral_is_periodic_and_preserves_the_harmonic_mean(self):
        pts = positions(4,"original")
        mesh = irregular(4,pts)
        t = np.array([.25,.375,-.125])
        _,a,err_a,gap_a = volume_reference(mesh,4,"original",t)
        _,b,err_b,gap_b = volume_reference(mesh,4,"original",t+[1,-2,3])
        self.assertLess(max(err_a,err_b,gap_a,gap_b),1e-5)
        np.testing.assert_allclose(a,b,rtol=0,atol=8e-14)
        np.testing.assert_allclose(np.average(a,axis=0,weights=mesh["vol"]),np.zeros(3),rtol=0,atol=1e-11)
