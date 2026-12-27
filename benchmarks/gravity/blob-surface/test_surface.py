"""REANA preflight checks of sign, geometry, work and angular momentum."""

import io
import unittest

import check_surface as audit


class Surface(unittest.TestCase):
    def test_inventory_and_masks(self):
        self.assertEqual(len(set(audit.FACES)), 1536)
        self.assertEqual(sum(any(face[2:]) for face in audit.FACES), 192)
        for key, count, boundary in (("core", 8, 24), ("offset", 12, 32)):
            region = audit.REGIONS[key]
            self.assertEqual(len(region), count)
            cut = [(lo, hi, image) for lo, hi, *image in audit.FACES
                   if (lo in region) != (hi in region)]
            self.assertEqual(len(cut), boundary)
            self.assertFalse(any(any(image) for _, _, image in cut))

    def test_mass_reversal(self):
        # The rate changes from +3 to -1, with a zero at 3/4 of this step.
        a, b = audit.gross(3, -1)
        self.assertEqual((a, b), (9*audit.DT/8, audit.DT/8))
        self.assertEqual(audit.gross(-1, 3), (a, b))
        self.assertEqual(audit.gross(-3, 1), (b, a))
        self.assertEqual(audit.gross(0, 0), (0, 0))

    def test_face_rejects_bad_quadrature_or_gross_exposure(self):
        data = (3, 0, 0, 0, 0, -1, 0, 0, 0, 0)
        q = (audit.DT, 0, 0, 0, 0)
        total = 1.25 * audit.DT
        self.assertEqual(audit.transfer((*data, *q, total))[0], q)
        for values in ((*data, *q, 0), (*data, 0, 0, 0, 0, 0, total)):
            with self.assertRaises(ValueError):
                audit.transfer(values)

    def test_work_uses_exterior_velocity_on_each_half_kick(self):
        # Unit mass evolves from velocity 2 to 4 through two +1 impulses.
        a = audit.Cell((1, 2, 0, 0, 3), audit.ZERO, (256, 0, 0))
        b = audit.Cell((1, 4, 0, 0, 9), audit.ZERO, (256, 0, 0))
        self.assertEqual(audit.kick_sources(a, b), (0, 2, 0, 0, 6))

    def test_face_and_internal_lever_arm_are_both_needed(self):
        # Synthetic interior transfer of y momentum along x. The net momentum
        # of both cells is fixed but their cell-centred angular momenta change.
        q = (1, 0, 0, 0, 2)
        shift = (0.25, 0, 1, 0, 0.25)
        before = [audit.Cell(q, audit.ZERO, audit.ZERO)] * 2
        after = [before[0]._replace(q=audit.diff(q, shift)), before[1]._replace(q=audit.add(q, shift))]
        faces = {(0, 1): (shift, 0.25, 0)}
        sources = [(0,) * 5] * 2
        both = audit.balance({0, 1}, before, after, sources, faces, audit.scales(q))
        self.assertEqual(both["face_torque"], audit.ZERO)
        self.assertEqual(both["arm_torque"], (0, 0, 1/8))
        for region in ({0}, {1}, {0, 1}):
            row = audit.balance(region, before, after, sources, faces, audit.scales(q))
            self.assertEqual(max(row["error"].values()), 0)
            self.assertEqual(row["outward"][0], 0.25 if region == {0} else 0)
            self.assertEqual(row["inward"][0], 0.25 if region == {1} else 0)

    def test_reject_incomplete_nonfinite_and_mislabelled_data(self):
        for line in ("", "C 0 nan", "C 0 1 2", "C 1 1"):
            with self.assertRaises(ValueError):
                audit.numbers(io.StringIO(line), ["C", "0"], 1)
        with self.assertRaises(ValueError):
            audit.read_case(io.StringIO("BLOB_SURFACE_V1 gravity 8 16 0.0078125\n"), "control")


if __name__ == "__main__":
    unittest.main()
