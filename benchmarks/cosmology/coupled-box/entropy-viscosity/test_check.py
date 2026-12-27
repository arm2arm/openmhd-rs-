"""Small algebra and damaged-input controls for the plane-viscosity reader."""
import math
import unittest

import check_viscosity as v


def layers(boost=0., deficit=1e-5):
    rows = []
    for i, velocity in enumerate((0., 0.125, -0.125, 0.)):
        m = 0.25
        q = velocity + boost
        u = v.K0 * m / (v.GAMMA - 1) - (deficit if i == 0 else -1e-5)
        rows.append((m, m*q, 0., 0., u + 0.5*m*q*q))
    return rows


class Viscosity(unittest.TestCase):
    def test_exact_oriented_pair(self):
        rows = layers()
        planes, faces, changes, _ = v.project(rows)
        self.assertAlmostEqual(planes[0][3], 0.125**3)
        self.assertAlmostEqual(faces[0][2], -4.e-5/0.125)
        self.assertAlmostEqual(faces[0][3], -2.e-5)
        self.assertEqual(changes[0], tuple(-x for x in changes[1]))
        self.assertEqual(changes[2], (0.,)*5)
        for i, row in enumerate(rows):
            moved = tuple(a+b for a, b in zip(row, changes[i]))
            self.assertGreaterEqual(v.thermal(moved), v.bound(row, len(rows)))
            self.assertAlmostEqual(v.thermal(moved) - v.thermal(row), planes[i][-1])

    def test_boost_and_conservation(self):
        first, second = [v.project(layers(speed)) for speed in [0., 0.5]]
        for x, y in zip(first[2], second[2]):
            self.assertAlmostEqual(x[1], y[1])
            self.assertAlmostEqual(y[4] - x[4], 0.5*x[1])
        for x, y in zip(first[0], second[0]):
            self.assertAlmostEqual(x[-1], y[-1])
        self.assertEqual([math.fsum(c) for c in zip(*second[2])], [0.]*5)

    def test_noop_and_infeasible_shear(self):
        rows = [layers(deficit=-1e-5)[0]]*4
        self.assertEqual(v.project(rows)[-1], (0., 0.))
        with self.assertRaises(ValueError):
            v.project([layers()[0]]*4)
        with self.assertRaises(ValueError):
            v.project(layers(deficit=0.0003))

    def test_periodic_rotation(self):
        rows = layers()
        a, b = v.project(rows)[1], v.project(rows[1:] + rows[:1])[1]
        self.assertEqual(a[1:] + a[:1], b)

    def test_damaged_record(self):
        rows = layers()
        planes, faces, changes, maxima = v.project(rows)
        after = [tuple(a+b for a, b in zip(s, c)) for s, c in zip(rows, changes)]
        lines = [f"C2_ENTROPY_VISCOSITY_V1 drift 4 0.5 {v.K0}"]
        for label, block in (("BEFORE", rows), ("AFTER", after), ("PLANE", planes), ("RIGHT", faces)):
            lines.extend(f"{label} {i} " + " ".join(map(str, row)) for i, row in enumerate(block))
        lines.append("END 4 " + " ".join(map(str, maxima)))
        v.ledger("\n".join(lines), "drift", 4, 0.5, rows)
        for old, new in (("RIGHT 0", "RIGHT 1"), ("drift", "linear"),
                         ("END 4", "END 4 nan"), ("0.125 ", "0.124 ")):
            with self.assertRaises(ValueError):
                v.ledger("\n".join(lines).replace(old, new), "drift", 4, 0.5, rows)


if __name__ == "__main__":
    unittest.main()
