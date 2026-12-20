"""Check sign, normalization, cancellation and native packet identity before collection."""
import io
import math
import unittest

import numpy as np

from measure import compare, digest, payload, read_native
from modes import E1, E2, GUIDE, harmonic, split


class Modes(unittest.TestCase):
    def test_quadrature_and_off_mode(self):
        target = np.tile(E2, (2, 1))
        field = .5*np.array(E1) + np.array([[.3], [-.1]])*target + .2*np.array(GUIDE)
        fit = harmonic(np.array([.25, .75]), field, target)
        self.assertAlmostEqual(fit["phase_radians"], math.pi/2)
        self.assertAlmostEqual(fit["amplitude_ratio"], .5)
        for key, expected in dict(gain=.25, phase=1., transverse=.03, axial=.04).items():
            self.assertAlmostEqual(fit["parts_squared"][key], expected)
        self.assertAlmostEqual(fit["relative_error_squared"], 1.32)

    def test_zero_field_has_no_phase(self):
        target = np.array([E1, E2])
        result = harmonic(np.array([.4, .6]), 0.*target, target)
        self.assertIsNone(result["phase_radians"])
        self.assertAlmostEqual(result["parts_squared"]["gain"], 1.)
        self.assertEqual(result["parts_squared"]["phase"], 0.)

    def test_signed_cancellation_with_one_zero_error(self):
        w = np.array([.5, .5])
        s = np.array([[.2, 0., 0.], [.2, 0., 0.]])
        p = np.array([[-.1, 0., 0.], [-.2, 0., 0.]])
        result = split(w, s+p, s, p, 0.*s)
        self.assertAlmostEqual(result["l1"], .5)
        self.assertAlmostEqual(result["signed"]["spatial"], 1.)
        self.assertAlmostEqual(result["signed"]["potential"], -.5)
        self.assertAlmostEqual(result["parts_squared"]["spatial_potential"], -6.)
        self.assertAlmostEqual(result["rms_squared"], .5)
        with self.assertRaisesRegex(ValueError, "additivity"):
            split(w, s+p, s, -p, 0.*s)

    def test_missing_replay_terms(self):
        s = np.array([[.1, 0., 0.]])
        p, r = .5*s, -.25*s
        result = split(np.ones(1), s+p+r, s, p, r)
        self.assertAlmostEqual(result["parts_squared"]["with_replay"], -.75)
        self.assertAlmostEqual(result["signed"]["replay"], -.25)

    def test_stream_and_checkpoint_are_distinct_links(self):
        snapshot = b"SNAPSHOT 257 1 1 0\nCELL a\nEND_SNAPSHOT 257\n"
        raw = b"header\n"+snapshot+b"footer\n"
        signed = dict(native_sha256=digest(raw)["sha256"], accepted_steps=257, native_bytes=len(raw))
        row = dict(after=dict(step=257), snapshot=digest(b"CELL a\n")["sha256"])
        self.assertEqual(read_native(io.BytesIO(raw), signed, 257), snapshot)
        self.assertEqual(payload(snapshot, (signed, row, "after")), b"CELL a\n")
        with self.assertRaisesRegex(ValueError, "native stream"):
            read_native(io.BytesIO(raw.replace(b"footer", b"foobar")), signed, 257)
        with self.assertRaisesRegex(ValueError, "checkpoint payload"):
            payload(snapshot.replace(b"CELL a", b"CELL b"), (signed, row, "after"))

    def test_corrupt_summary_and_residual(self):
        for other in ({"x": [1.e-9]}, {"x": []}, {}, {"x": [math.nan]}):
            with self.assertRaises(ValueError):
                compare({"x": [0.]}, other)


if __name__ == "__main__":
    unittest.main()
