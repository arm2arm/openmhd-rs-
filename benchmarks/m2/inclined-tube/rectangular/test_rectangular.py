"""Flat, standard-library controls for the rectangular tube replay."""

import gzip
from hashlib import sha256
import io
import unittest

import rectangular as r


class Rectangular(unittest.TestCase):
    def test_translation(self):
        for g, shift in ((r.COARSE, 1), (r.FINE, 2)):
            self.assertEqual(g.COUNT, 2 * g.N**3)
            self.assertEqual(g.DT * 4 * g.N, 1/16)
            for motion in ("fixed", "boost"):
                self.assertEqual(r.previous(g, g.index(shift, shift, 2*shift), motion), 0)
                self.assertEqual(g.position(r.previous(g, 0, motion)),
                                 (g.N-shift, g.N-shift, 2*g.N-2*shift))
            self.assertEqual(r.previous(g, g.COUNT-1, "comoving"), g.COUNT-1)
        self.assertEqual(r.COARSE.N, 16)
        with self.assertRaises(ValueError):
            r.grid(64)

    def test_stage_eligibility(self):
        stage = (1, 1, 1e-9, 1e-12, 1e-9)
        for rhs in (0, 1e-31, 1e-30):
            stats = r.stage_summary([stage]*2, [(0, rhs), (5, 1)])
            self.assertEqual(stats["failed"], ["active Fourier stage"])
        stats = r.stage_summary([stage]*4, [(0, 2e-30), (0, 0), (1, 2), (3, 5)])
        self.assertEqual(stats["failed"], [])
        self.assertEqual(stats["active_zero_iteration_stages"], 1)
        self.assertEqual(stats["fallback_stages"], 2)
        self.assertEqual(stats["iterative_steps"], 1)
        self.assertEqual(stats["iterations"], 4)
        self.assertEqual(stats["fallbacks"][0]["step"], 2)
        invalid = (0, 1, 2e-9, 2e-12, 2e-9)
        self.assertEqual(len(r.stage_summary([invalid]*2, [(0, 1)]*2)["failed"]), 4)

    def test_bad_fourier(self):
        self.assertEqual(r.fourier(io.StringIO("F 2 0 6 4e-3\n"), 2, 0), (6, 0.004))
        for line in ("", "F 2 1 4 0", "F 1 0 4 0", "S 2 0 4 0", "F 2 0 0", "F 2 0 0 1 2",
                     "F 2 0 -1 1", "F 2 0 1.0 0", "F 2 0 0 nan", "F 2 0 1 inf", "F 2 0 0 -1"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                r.fourier(io.StringIO(line), 2, 0)

    def test_archived_frame_limits(self):
        q = [0.]*19
        q[3] = r.COARSE.VOLUME
        for field in range(4, 15):
            trial = q.copy()
            scale = q[3]*1e-8 if field < 9 else r.COARSE.FIELD*1e-7
            trial[field] = 0.99*scale
            self.assertTrue(r.difference([trial], [q])["passed"])
            trial[field] = 1.01*scale
            self.assertFalse(r.difference([trial], [q])["passed"])
        for start in (9, 12):
            trial = q.copy()
            trial[start:start+2] = [8e-11]*2
            self.assertFalse(r.difference([trial], [q])["passed"])
        trial = q.copy()
        trial[18] = 1e-8
        self.assertTrue(r.difference([trial], [q])["passed"])
        trial[18] = 1.1e-8
        self.assertFalse(r.difference([trial], [q])["passed"])
        with self.assertRaises(ValueError):
            r.difference([q], [q, q])

    def test_seed_identity(self):
        q = [0.]*19
        boosted = q.copy()
        boosted[5:9] = [1., -2., 3., 4.]
        self.assertTrue(r.seed_equal([boosted], [q]))
        self.assertFalse(r.seed_equal([q], [q, q]))
        for field in (0, 1, 2, 9, 10, 11, 12, 13, 14):
            changed = q.copy()
            changed[field] = 1e-20
            self.assertFalse(r.seed_equal([changed], [q]))

    def test_boost(self):
        for g in (r.COARSE, r.FINE):
            v = g.VOLUME
            fixed = (0, 0, 0, v, v, v, v, 2*v, 4.5*v) + (0,)*9 + (1,)
            boosted = (0, 0, 0, v, v, 3*v, 0, 2.5*v, 9.125*v) + (0,)*9 + (1,)
            changed = list(boosted)
            changed[12:15] = [3e-6, -4e-6, 0]
            errors = g.boost_errors([fixed]*g.COUNT, [changed]*g.COUNT)
            self.assertEqual(errors["conserved_density_component_l1"], [0]*5)
            self.assertEqual(errors["pressure_l1"], 0)
            self.assertAlmostEqual(errors["magnetic_l1_over_scale"], 0.005)

    def test_receipt(self):
        native = b"END 0\n"
        packed = gzip.compress(native[:-1])
        solver = "a"*64
        job = dict(args=["timeout", "5400", "./solver", "rectangular", "seed", "32", "4"],
                   cpu=4, threads=4, memory="12Gi", group="rect27s", inputs={"solver": solver},
                   return_code=0, command_sha256="b"*64, image_sha256="c"*64,
                   name="om26-rect27s-seed-32.1", resources=["x86_64", "1", "max 100000", "12884901888"],
                   compression="gzip", trailing_lfs_removed=1,
                   output_sha256=sha256(native).hexdigest(), archived_sha256=sha256(packed).hexdigest())
        r.receipt("seed", 32, job, solver)
        with r.packet(packed, job) as stream:
            self.assertEqual(stream.read(), native.decode("ascii"))
        for change in (dict(group="rect27b"), dict(inputs={"solver": "b"*64}), dict(memory="8Gi"),
                       dict(name="om26-rect27s-seed-16.1"), dict(return_code=1),
                       dict(args=job["args"][:-2]+["16", "4"])):
            with self.assertRaises(ValueError):
                r.receipt("seed", 32, dict(job, **change), solver)
        for change in (dict(archived_sha256="a"*64), dict(output_sha256="a"*64), dict(trailing_lfs_removed=0)):
            with self.assertRaises(ValueError):
                r.packet(packed, dict(job, **change))


if __name__ == "__main__":
    unittest.main()
