"""Independent identities for the trace correction on small jittered cells."""

import unittest

import numpy as np

from m2b_o02 import face_divergence
from m2b_periodic_geometry import irregular
from m2c_shared_face_spatial import positions
from trace_step import curl, curl_adjoint, divergence_adjoint, face_weights, step


class TraceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mesh = irregular(4, positions(4, "seed1"))
        rng = np.random.default_rng(42)
        cls.traces = rng.normal(size=cls.mesh["normal"].shape)
        cls.field = rng.normal(size=cls.mesh["cell"].shape)
        cls.scalar = rng.normal(size=len(cls.field))

    def test_weighted_adjoint_pair(self):
        m, b, q, f = self.mesh, self.field, self.scalar, self.traces
        v, w = m["vol"], face_weights(m)
        self.assertAlmostEqual(w.sum(), 1.0, delta=1e-12)
        self.assertAlmostEqual(np.sum(v*q*face_divergence(m, b)),
                               np.sum(v[:, None]*b*divergence_adjoint(m, q)), delta=1e-12)
        self.assertAlmostEqual(np.sum(v[:, None]*b*curl(m, f)),
                               np.sum(w[:, None]*f*curl_adjoint(m, b, w)), delta=1e-12)

    def test_periodic_orientation_and_mean(self):
        m, b, f = self.mesh, self.field, self.traces
        self.assertTrue(np.any(m["image"] != 0))
        reverse = dict(m, left=m["right"], right=m["left"], image=-m["image"],
                       face=m["face"]-m["image"], normal=-m["normal"])
        delta, _ = step(m, b)
        flipped, _ = step(reverse, b)
        np.testing.assert_allclose(curl(m, f), curl(reverse, f), atol=1e-12, rtol=0)
        np.testing.assert_allclose(delta, flipped, atol=1e-12, rtol=0)
        budget = np.sum(m["vol"][:, None]*curl(m, delta), axis=0)
        np.testing.assert_allclose(budget, 0, atol=1e-12)

    def test_constants_and_face_gauge(self):
        m, f = self.mesh, self.traces
        shift = np.array([0.3, -0.2, 0.4])
        delta, _ = step(m, np.broadcast_to(shift, self.field.shape))
        np.testing.assert_allclose(curl(m, delta), 0, atol=1e-12)
        # Uniform trace shifts and face-normal components are in the curl kernel.
        def corrected(traces):
            b = curl(m, traces)
            increment, _ = step(m, b)
            return curl(m, traces + increment)

        np.testing.assert_allclose(corrected(f), corrected(f + shift + m["normal"]),
                                   atol=1e-12, rtol=0)
        zero, _ = step(m, np.zeros_like(self.field))
        np.testing.assert_array_equal(zero, np.zeros_like(f))

    def test_line_minimum_and_signed_exchange(self):
        m, b = self.mesh, self.field
        trace, certificate = step(m, b)
        delta = curl(m, trace)
        self.assertGreater(certificate["alpha"], 0)
        q, dq = face_divergence(m, b), face_divergence(m, delta)
        self.assertGreater(np.sum(m["vol"]*q*q), certificate["minimum_face_rms"]**2)
        self.assertAlmostEqual(np.sum(m["vol"]*(q+dq)*dq), 0, delta=1e-12)
        self.assertAlmostEqual(np.sum(m["vol"]*(q+dq)), 0, delta=1e-12)

    def test_reject_missing_periodic_lift(self):
        with self.assertRaises(ValueError):
            face_weights(dict(self.mesh, image=0))


if __name__ == "__main__":
    unittest.main()
