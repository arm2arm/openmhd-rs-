"""Controls for the independent M01 and M02 geometry and conservation measurements."""
import math
import struct
import unittest

from check_rates import reference
from check_shear import MAGNETIC, pressure
from ladders import orders, registered, summarize
from records import Reader


class MotionMeasurementTests(unittest.TestCase):
    def test_complete_periodic_face_inventory_and_seam_orientation(self):
        cells,faces=reference(4,False,True,True,0.)
        self.assertEqual((len(cells),len(faces)),(64,192))
        area,normal,disp,w=faces[(0,3,(-1,0,0))]
        self.assertEqual((area,normal,disp,w),(1/16,(-1,0,0),(-1/8,0,0),-2.))
        moved,moved_faces=reference(4,False,True,True,5.25)
        self.assertEqual(moved_faces,faces)
        self.assertEqual(moved[0]["center"],[10.625,-5.125,2.75])

    def test_bounded_product_keeps_both_physical_wall_speeds_zero(self):
        cells,faces=reference(4,True,False,False,0.)
        walls=[(key,v) for key,v in faces.items() if not key[2]]
        self.assertEqual(len(walls),6*16)
        self.assertTrue(all(w==0 for _,(_,_,_,w) in walls))
        self.assertEqual(faces[(0,0,())][1],(-1,0,0))
        self.assertEqual(faces[(63,5,())][1],(0,0,1))
        self.assertAlmostEqual(math.fsum(c["volume"] for c in cells.values()),1.,places=14)
        self.assertGreater(max(abs(c["volume_rate"]) for c in cells.values()),0.)

    def test_centered_volume_difference_has_signed_cubic_remainder(self):
        c,_=reference(4,True,True,False,0.)
        cell=max(c,key=lambda i:abs(c[i]["cubic_coefficient"]))
        h=1/32
        minus,_=reference(4,True,True,False,-h)
        plus,_=reference(4,True,True,False,h)
        d=(plus[cell]["volume"]-minus[cell]["volume"])/(2*h)
        expected=c[cell]["cubic_coefficient"]*h*h
        self.assertGreater(abs(expected),1e-10)
        self.assertAlmostEqual((d-c[cell]["volume_rate"])/expected,1.,places=7)

    def test_induction_and_total_energy_enter_pressure_recovery(self):
        b_energy=sum(x*x for x in MAGNETIC)/2
        kinetic=(.3**2+.2**2+.4**2)/2
        state=(1.,.3,-.2,.4,1.5+kinetic+b_energy,*MAGNETIC)
        self.assertAlmostEqual(pressure(state,5/3),1.)
        changed=(*state[:7],0.)
        self.assertGreater(pressure(changed,5/3),1.02)

    def test_binary_reader_rejects_reversed_keys_truncation_and_trailing_bytes(self):
        body=struct.pack("<BQQiii",1,3,2,0,0,0)
        with self.assertRaisesRegex(ValueError,"face key"):
            Reader(body).face(64)
        with self.assertRaises(struct.error):
            Reader(body[:13]).face(64)
        with self.assertRaisesRegex(ValueError,"extra bytes"):
            Reader(b"z").finish()

    def test_ladder_requires_both_refinements_and_all_original_cases(self):
        self.assertEqual(orders([1.,.25,.0625]),[2.,2.])
        self.assertEqual(orders([1.,.0625,.125]),[4.,-1.])
        self.assertIsNone(orders([0.,0.,0.]))
        self.assertEqual(len(registered("m01")),20)
        self.assertEqual(len(registered("m02")),6)
        with self.assertRaisesRegex(ValueError,"incomplete"):
            summarize("m02",{})


if __name__=="__main__":
    unittest.main()
