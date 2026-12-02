from fractions import Fraction as F
import struct
import unittest

from compare_coupled_branches import Face, Step
from compare_metric_event_windows import compare, endpoint_cells, exchange_terms


def word(number):
    return struct.pack(">d",number).hex().encode()


def branch(level, *, absent=False):
    result = dict(level=level,initial="same",ticks=2,duration=F(2),scales=(F(1),)*9)
    yield result
    cells = endpoint_cells(b" ".join([b"CELL",b"owner",b"0",b"0",b"0",*map(word,range(1,36))])+b"\n")
    face = Face((F(1),)*9,(F(1),)*9,(F(0),)*8)
    width = 2 >> level
    for start in range(0,2,width):
        faces = {} if absent and start==1 else {("owner","peer",(0,-1,0)):face}
        yield Step(start,start+width,F(width),faces,cells)


class EventPairTests(unittest.TestCase):
    def test_actual_equal_rate_and_cell_columns_agree_in_nested_bins(self):
        result = compare(branch(0),branch(1))
        self.assertTrue(result["passed"])
        self.assertEqual(result["intervals"],[1,2])
        self.assertEqual(result["exchanges"]["counts"],dict(face_bins=2,coarse_only=0,fine_only=0))
        self.assertEqual(result["final_state"]["gas_max"],[0]*5)

    def test_missing_fine_face_contributes_to_physical_difference(self):
        result = compare(branch(0),branch(1,absent=True))
        self.assertFalse(result["passed"])
        self.assertEqual(result["exchanges"]["counts"]["coarse_only"],1)
        self.assertEqual(result["exchanges"]["scaled"]["signed_with_clock_upper"][:8],[1]*8)
        self.assertTrue(result["final_state"]["within_pair_tolerance"])

    def test_exchange_rows_distinguish_physical_gcl_and_corrected_columns(self):
        row = [b"EVENT_EXCHANGE",b"a",b"b",b"0",b"-1",b"0",*map(word,range(54))]
        parsed = exchange_terms(row)
        self.assertEqual(parsed.old,tuple(range(6,14))+(0,))
        self.assertEqual(parsed.predicted,tuple(range(14,22))+(1,))
        self.assertEqual(parsed.gcl,tuple(range(30,38)))
        with self.assertRaisesRegex(ValueError,"native physical face row"):
            exchange_terms(row[:-1])
