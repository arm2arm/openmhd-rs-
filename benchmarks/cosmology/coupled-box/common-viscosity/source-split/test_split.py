"""Small algebra and provenance controls. Only split.py and the standard library are needed."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import split as s


class SourceSplit(unittest.TestCase):
    def test_identity(self):
        # Unequal transfers, nonzero curvature and a nonzero midpoint remainder.
        result = s.terms(0.5, 1., 2., 0., 1., 0.25, 0., 2., 0.5, 0.75)
        self.assertEqual(result["work"], 1.5)
        self.assertEqual(result["transport"], 0.)
        self.assertEqual(result["curvature"], 0.5)
        self.assertEqual(result["centering"], 0.25)
        self.assertEqual(result["nominal_residual"], 0.75)
        self.assertEqual(result["split_error"], 0.)
        # A common offset in all three potential averages cancels.
        self.assertEqual(result, s.terms(0.5, 1., 2., 0., 9., 8.25, 8., 2., 0.5, 0.75))
        with self.assertRaisesRegex(ValueError, "gradient"):
            s.terms(0.5, 1., 2., 0., 1., 0.25, 0., 1., 0.5, 0.75)

    def test_transport(self):
        # A negative through-flux on a linear potential. Reflection swaps
        # the faces and negates positive-x flux, momentum and acceleration.
        forward = s.terms(0.25, 0.5, -2., -2., 0.25, 0.125, 0., 1., -0.5, -0.25)
        reflected = s.terms(0.25, 0.5, 2., 2., 0., 0.125, 0.25, -1., 0.5, -0.25)
        self.assertEqual(forward, reflected)
        self.assertEqual(forward["work"], -0.5)
        self.assertEqual(forward["transport"], -0.25)
        self.assertEqual(forward["curvature"], 0.)
        self.assertEqual(forward["centering"], 0.)
        # The nominal residual vanishes even with two nonzero spatial terms.
        balanced = s.terms(0.5, 1., 1., -1., 1., 0.25, 0., 2., 0.25, 0.5)
        self.assertEqual(balanced["nominal_residual"], 0.)
        self.assertEqual(balanced["transport"], -0.5)
        self.assertEqual(balanced["curvature"], 0.5)

    def test_impulses(self):
        # Different masses at the two kicks and a closing correction of either sign.
        for final in (-1., 0., 0.5):
            jbar, debit, kinetic, change, correction = s.impulses(2., 1., 4., -2., 0.5, -0.5, final)
            self.assertEqual(jbar, -0.5)
            self.assertEqual(debit, (1.5**2-1.)/4)
            self.assertEqual(kinetic, debit+((-2.5)**2-4)/8)
            self.assertEqual(change, final+0.5)
            self.assertEqual(correction, ((-2.+final)**2-(-2.5)**2)/8)
        with self.assertRaises(ValueError):
            s.impulses(1., 0., 0., 1., 0., 1., 2.)

    def test_normalization(self):
        start = [(1., 0., 0., 0., 1.), (2., 1., 2., 2., 4.25)]
        p = [2*(s.GAMMA-1), 4*(s.GAMMA-1)]
        self.assertEqual(s.normalization(start, p, 3., 3.), 3.)
        for pressure, analytical, report in ((p[::-1][:1], 3., 3.), ([0., p[1]], 3., 3.),
                                             (p, 3.1, 3.), (p, 3., 3.1), (p*2, 3., 3.)):
            with self.assertRaises(ValueError):
                s.normalization(start, pressure, analytical, report)
        # Relative mismatch is significant even below the absolute tolerance.
        with self.assertRaisesRegex(ValueError, "normalization"):
            s.normalization([(1., 0., 0., 0., 1e-8)], [1e-8*(s.GAMMA-1)], 1e-8, 1e-8+1e-16)

    def test_receipts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            csv, ledger = b"example\n", b"raw ledger\n"
            (root / "case.csv").write_bytes(csv)
            (root / "case.visc").write_bytes(ledger)
            digests = dict(csv_sha256=sha256(csv).hexdigest(), ledger_sha256=sha256(ledger).hexdigest())
            args = ("./solver --infall --threads 4 --limited-linear --paired-impulse "
                    "--common-viscosity scaled exchange.visc 16 1536 0.0625 --stop-at-step 8").split()
            job = dict(inputs={"solver": "bin"}, return_code=0, args=args, threads=4, cpu=4,
                       ledger_sha256=digests["ledger_sha256"], output_sha256=digests["csv_sha256"],
                       archived_sha256=digests["csv_sha256"], trailing_lfs_removed=0)

            def read(**changes):
                return s.receipt(root, "case", {**job, **changes}, "bin", digests, "linear", 16, 1536)

            self.assertEqual(read(), (csv, ledger))
            for bad in (dict(return_code=1), dict(inputs={"solver": "other"}), dict(args=args[:-2]),
                        dict(trailing_lfs_removed=1), dict(ledger_sha256="wrong"), dict(cpu=8)):
                with self.assertRaises(ValueError):
                    read(**bad)
            (root / "case.visc").write_bytes(ledger.rstrip())
            with self.assertRaises(ValueError):
                read()
            (root / "case.csv").unlink()
            with self.assertRaises(FileNotFoundError):
                read()


if __name__ == "__main__":
    unittest.main()
