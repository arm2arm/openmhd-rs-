import math
import unittest

from oblique_wave import END
from review_boost import compare_snapshot, undo_boost


BOOST = (10., 7., -3.)


def cells():
    a = [0.]*35
    a[:3] = [.875,.30,.125]
    a[3:7] = [.01,-.02,.03,.125]
    a[7:12] = [.125,.0125,.025,.0375,.1]
    a[16:21] = [.22,.50,.61,1.,.1]
    q = a[7:12]
    b = a.copy()
    b[8:11] = [p+q[0]*u for p,u in zip(q[1:4],BOOST)]
    b[11] = q[4] + sum(p*u for p,u in zip(q[1:4],BOOST)) + q[0]*sum(u*u for u in BOOST)/2
    lift = [x+u*END for x,u in zip(a[:3],BOOST)]
    b[:3] = [v%1. for v in lift]
    return {"id": ((0,0,0),a)}, {"id": (tuple(map(math.floor,lift)),b)}


class BoostPairTests(unittest.TestCase):
    def test_deboosts_moving_cells_pressure_and_conserved_energy(self):
        base, shifted = cells()
        self.assertNotEqual(base["id"][0], shifted["id"][0])
        for x,y in zip(undo_boost(shifted["id"][1][7:12],BOOST),base["id"][1][7:12]):
            self.assertAlmostEqual(x,y,places=14)
        result = compare_snapshot(base,shifted,END,BOOST,1)
        self.assertTrue(result["geometry_passed"])
        self.assertTrue(result["state_passed"])
        self.assertLess(result["maximum_normalized_L1"],1e-13)

    def test_correct_geometry_does_not_hide_pressure_or_magnetic_changes(self):
        for index in (20,17):
            with self.subTest(index=index):
                base, shifted = cells()
                shifted["id"][1][index] += 1e-5
                result = compare_snapshot(base,shifted,END,BOOST,1)
                self.assertTrue(result["geometry_passed"])
                self.assertFalse(result["state_passed"])

    def test_wrong_winding_keeps_state_comparison_but_fails_geometry(self):
        base, shifted = cells()
        winding, values = shifted["id"]
        shifted["id"] = ((winding[0]-1,*winding[1:]),values)
        result = compare_snapshot(base,shifted,END,BOOST,1)
        self.assertTrue(result["state_passed"])
        self.assertFalse(result["geometry_passed"])
