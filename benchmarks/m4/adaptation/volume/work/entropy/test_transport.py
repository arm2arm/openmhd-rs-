"""Analytic controls for the moving-face entropy replay."""
import math
import unittest

import transport as t


class Transport(unittest.TestCase):
    def setUp(self):
        self.left = dict(m0=2., v0=1., rhop=3., s0=1., sp=-1.)
        self.right = dict(m0=5., v0=1., rhop=7., s0=-2., sp=4.)

    def test_two_donors(self):
        fm, corr, up, mean = t.flux(self.left, self.right, (2., -2.), 0.)
        self.assertEqual((fm, corr), (0., 0.))
        self.assertEqual(up, -3*t.DT)
        self.assertEqual(mean, -2*t.DT)
        rev = t.flux(self.right, self.left, (-2., 2.), 0.)
        self.assertEqual(rev, (-fm, -corr, -up, -mean))

    def test_metric_shift(self):
        args = (self.left, self.right, (-4., 1.), 0.25)
        fm, ds, up, mean = t.flux(*args)
        self.assertEqual(fm, -1.5*t.DT-17/16)
        self.assertEqual(ds, -17/16)
        self.assertEqual(up, ds+3.5*t.DT)
        self.assertEqual(mean, ds+1.75*t.DT)
        for offset in (3., -2.):
            moved = t.flux(*args, shift=offset)
            self.assertEqual(moved[2:], (up+offset*fm, mean+offset*fm))
        self.assertEqual(t.flux(*args, self_image=True), t.flux(*args[:3], 0.))

    def test_signed_incidence(self):
        dm = 2*t.DT
        cells = {}
        for i, sign in ((0, -1.), (1, 1.)):
            cells[i] = dict(m0=1., m1=1.+sign*dm, v0=1., rhop=1., before=2., s0=2., sp=2.,
                            after=2., s1=2., up=sign*2*dm, mean=sign*2*dm)
        face = (dm, 2., 2., 0., 0., 2*dm, 2*dm)
        faces = {(0, 1, 0, 0, 0): face, (1, 1, 1, 0, 0): face}
        check = t.balance(cells, faces)
        for name in t.ESTIMATES:
            self.assertEqual(check["residual"][name]["absolute"], 0.)
        for k in (0, 4, 5, 6):
            row = list(face)
            row[k] += 1e-10
            with self.assertRaises(ValueError):
                t.balance(cells, {(0, 1, 0, 0, 0): row})
        with self.assertRaises(ValueError):
            t.balance(cells, {(1, 0, 0, 0, 0): face})

    def test_malformed_records(self):
        for value in (math.inf, math.nan):
            with self.assertRaises(ValueError):
                t.numbers([value], 1)
        for packet in ("", "FACE_ENTROPY_V1 off 1 4 64 64", f"FACE_ENTROPY_V1 off {t.DT} 4 64 64\nEND 4"):
            with self.assertRaises(ValueError):
                t.read(packet.encode(), "off")

    def test_cell_reference_change(self):
        state = dict(m0=1., m1=1., v0=1., rhop=1., before=0., s0=0., sp=0.,
                     after=0., s1=0., up=0., mean=0.)
        cells = {0: state, 1: dict(state, m1=1.+5e-14)}
        with self.assertRaisesRegex(ValueError, "cell reference change"):
            t.balance(cells, {(0, 1, 0, 0, 0): (0.,)*7})

    def test_fixed_image_support(self):
        rows = [f"FACE_ENTROPY_V1 off {t.DT} 4 64 64"]
        for k in range(t.COUNT):
            witness = f"{k:064x}"
            rows.append(f"STEP {k+1} {k*t.DT} {(k+1)*t.DT} 64 32 {witness} {witness}")
            rows.extend(f"CELL {i} 0.015625 0.015625 0.015625 0.015625 0 0 0 0 0 0 0 1"
                        for i in range(64))
            rows.extend(f"FACE {i} {i+1} 0 0 0 0 1 1 {t.DT} 0 0 0" for i in range(0, 64, 2))
        packet = "\n".join(rows+["END 4"]).encode()
        self.assertEqual(len(t.read(packet, "off")[1]), 4)
        for edit, reason in [(b"FACE 0 0 0", "invalid image"), (b"FACE 0 1 1", "changed face support")]:
            with self.assertRaisesRegex(ValueError, reason):
                t.read(packet.replace(b"FACE 0 1 0", edit, 1), "off")
        # A small jump at every cell may violate global conservation.
        start, rest = packet.split(b"STEP 2")
        moved = rest.replace(b"0.015625 0.015625 0.015625 0.015625",
                             b"0.015625000005 0.015625000005 0.015625 0.015625")
        with self.assertRaisesRegex(ValueError, "periodic mass"):
            t.read(start+b"STEP 2"+moved, "off")


if __name__ == "__main__":
    unittest.main()
