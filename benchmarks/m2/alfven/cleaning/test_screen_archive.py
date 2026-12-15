"""Portable corruption checks on the normal equation ledger."""
from copy import deepcopy
import unittest

from screen_archive import ABSOLUTE, FLOOR, NORMAL, check_rows, summarize


class Checks(unittest.TestCase):
    def setUp(self):
        old = dict(field=ABSOLUTE, defect=0., normal=NORMAL, rhs=1.e-6, swapped=.5,
                   unscreened=.5, static=0.)
        self.rows = [dict(first=0, last=9, old=old, star=dict(old, swapped=1.))]
        self.ticks = [dict(first=0, last=9)]

    def test_sensitivity_and_floor(self):
        result = summarize(check_rows(self.rows, self.ticks))
        self.assertEqual(result["sensitive_stages"], dict(swapped=2, unscreened=2, static=0))
        self.rows[0]["old"].update(rhs=FLOOR)
        with self.assertRaisesRegex(ValueError, "zero RHS"):
            check_rows(self.rows, self.ticks)
        self.rows[0]["old"].update(normal=FLOOR, unscreened=FLOOR, swapped=.5*FLOOR)
        self.assertEqual(summarize(check_rows(self.rows, self.ticks))["below_floor"], 1)

    def test_swapped_stages_and_changed_clock(self):
        row = self.rows[0]
        for rows in ([], self.rows*2, [dict(row, last=8)], [dict(row, first=False)],
                     [dict(row, old=row["star"], star=row["old"])], [dict(row, star={})]):
            with self.assertRaises(ValueError):
                check_rows(rows, self.ticks)

    def test_separate_equations_and_nonfinite_controls(self):
        for k, v in (("normal", 1.01*NORMAL), ("field", 1.1*ABSOLUTE), ("defect", 2*ABSOLUTE),
                     ("static", float("nan")), ("unscreened", float("inf")), ("rhs", False),
                     ("swapped", 0.), ("normal", -.01)):
            rows = deepcopy(self.rows)
            rows[0]["star"][k] = v
            with self.subTest(key=k), self.assertRaises(ValueError):
                check_rows(rows, self.ticks)


if __name__ == "__main__":
    unittest.main()
