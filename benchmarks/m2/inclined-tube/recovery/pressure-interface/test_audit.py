"""Small stage and record-integrity checks for REANA."""
import unittest

from audit import budgets, lines, stage_data


class Check(unittest.TestCase):
    def test_limit(self):
        row = [1e-11, 1e-9, 1., 1., 1e-9, 1e-10, 0., 0., 0., 0.]
        budgets(row)
        for k, v in enumerate([2e-11, 2e-9, 0., 0., 2e-9, -2e-10, float("nan")]):
            with self.assertRaisesRegex(ValueError, "stage limit"):
                budgets(row[:k]+[v]+row[k+1:])

    def test_records(self):
        self.assertEqual(lines("test path ... CURVE 0 xyz\nCURVE 1 abc", "CURVE"),
                         ["0 xyz", "1 abc"])
        h = "a"*64
        log = (f"SENSOR 1 {h} {h}\nFLUX 6 6 0.1 {h}\nCHECK 0 0 1 1 0 0 0 0 0 0\n")*4
        rows = [dict(step=i, field=h, mask=dict(marked=1, selected=6, marks=h)) for i in (11, 12)]
        def read(data):
            return stage_data(16, "short", "interface", data, rows, [])
        self.assertEqual(read(log)["selected"], 24)
        for x in (log.replace(h, "b"*64, 1), log.replace("6 6", "5 5"),
                  log.replace("CHECK", "NONE", 1)):
            with self.assertRaises(ValueError):
                read(x)
