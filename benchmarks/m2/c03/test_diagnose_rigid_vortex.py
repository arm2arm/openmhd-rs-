"""Synthetic checks of the --watch trace reader (no campaign data)."""

import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np

from diagnose_rigid_vortex import face_internal, main


def words(values):
    return " ".join(struct.pack(">d", float(v)).hex() for v in values)


def cell_line(step, label, role, cid, conserved, field=(0.1, 0.0, 0.0), volume=0.125, previous=1.0):
    q = np.array(conserved, float)
    u = q / volume
    v = u[1:4] / u[0]
    b = np.array(field, float)
    split = [u[0], *v, u[4], 0.5 * u[0] * v @ v, 0.5 * b @ b,
             (5 / 3 - 1) * (u[4] - 0.5 * (u[0] * v @ v + b @ b))]
    values = [0.25, 0.25, 0.25, volume, *q, 0, 0, 0, 0, *b, *b, 0, 0, 0, *split, previous]
    return f"WATCH_CELL {step} {label} {role} {cid} 0 0 0 {words(values)}"


def face_line(step, label, cid, sign, peer, exchange):
    values = [0.25, 1, 0, 0, 0.25, 0, 0, *exchange]
    return f"WATCH_FACE {step} {label} {cid} 0 {sign} {peer} 0 0 0 {words(values)}"


def stage_line(step, label, p_min):
    v = [0.1 * step, 0.1 * step + 0.1, 0.1, 0.2, 0, 0, 0, 0.5, p_min]
    return f"STAGE {step} {label} 1 4 6 {words(v)}"


class WatchReader(unittest.TestCase):
    def test_budget_and_checks(self):
        a, b = "a" * 32, "b" * 32
        old = [0.125, 0.0, 0.0, 0.0, 0.5]
        # Cell a loses 0.01 energy through a face where it is canonical left (sign +1)
        # and gains mass 0.002 through a face where it is canonical right (sign -1).
        exchange_left = [0, 0, 0, 0, 0.01, 0, 0, 0]
        exchange_right = [0.002, 0, 0, 0, 0, 0, 0, 0]
        new = [0.127, 0.0, 0.0, 0.0, 0.49]
        lines = [stage_line(1, "corrector", 1.0), cell_line(1, "corrector", "low0", a, old)]
        p_new = (5 / 3 - 1) * (new[4] / 0.125 - 0.5 * 0.01)
        for label in ("predictor", "corrector"):
            lines += [stage_line(2, label, p_new),
                      f"WATCH_STAGE 2 {label} 2 {struct.pack('>d', p_new).hex()}",
                      cell_line(2, label, "low0", a, new),
                      cell_line(2, label, "nb", b, old),
                      face_line(2, label, a, 1, b, exchange_left),
                      face_line(2, label, a, -1, b, exchange_right)]
        with tempfile.TemporaryDirectory() as folder:
            trace = Path(folder) / "watch.out"
            trace.write_text("\n".join(lines) + "\n")
            report = main(trace, Path(folder) / "out.json")
        self.assertTrue(report["checks"]["stage_minimum_reproduced"])
        self.assertEqual(report["checks"]["face_balance_cells"], 2)
        self.assertLess(report["checks"]["face_balance_worst_relative"], 1e-15)
        self.assertEqual(report["cell"]["id"], a)
        budget = report["history"][-1]["budget"]
        self.assertAlmostEqual(budget["total_energy_from_faces"], -0.01, places=15)
        self.assertAlmostEqual(budget["mass_change"], 0.002, places=15)
        self.assertAlmostEqual(budget["internal_change"], -0.01, places=15)
        self.assertEqual(report["neighbours"], [b, b])
        shares = [f["internal_magnetic_change"] for f in report["history"][-1]["faces"]]
        self.assertAlmostEqual(sum(shares), budget["internal_change"] + budget["magnetic_change"], places=15)

    def test_face_internal_share(self):
        # Matter entering at the cell's own velocity and specific energy adds no internal energy.
        v = np.array([1.0, -2.0, 0.5])
        inflow = 0.002 * np.array([1.0, *v, 0.5 * (v @ v), 0, 0, 0])
        self.assertAlmostEqual(face_internal(-inflow, v), 0.0, places=15)
        # Energy leaving with no mass or momentum is all internal (or magnetic) energy.
        self.assertAlmostEqual(face_internal([0, 0, 0, 0, 0.003, 0, 0, 0], v), -0.003, places=15)


if __name__ == "__main__":
    unittest.main()
