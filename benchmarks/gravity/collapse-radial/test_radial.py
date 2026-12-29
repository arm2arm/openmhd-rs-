"""Reader controls for separate single-method REANA jobs."""
import gzip
import math
import unittest

import radial as r


class Radial(unittest.TestCase):
    def test_domain_integrals(self):
        for n in (128, 256, 512):
            self.assertAlmostEqual(math.fsum(r.cloud(n)), 1., delta=1e-12)
            self.assertAlmostEqual(math.fsum(r.volume(i, n) for i in range(2*n)), 32*math.pi/3)
            self.assertAlmostEqual(math.fsum(r.center(i, n)*r.volume(i, n) for i in range(n)), math.pi)

    def test_diagonal_shell(self):
        phi, acc = r.field(.5, [.5], [2.], .75)
        # D+ = 1.25, D- = 0.75. The shell's own binding and radial force are nonzero.
        self.assertAlmostEqual(phi, -2.)
        self.assertAlmostEqual(acc, -.8)
        self.assertAlmostEqual(r.field(.25, [.5], [1.], .1)[0], r.field(.5, [.25], [1.], .1)[0])

    def test_step_control(self):
        self.assertEqual(r.clock_step((.15, .15, 1., .4, 1., 1.), 0., .2, 2), .15)
        self.assertEqual(r.clock_step((.2, .2, 1., .5, 1., 1.), 0., .2, 1), .2)
        for pos, bad in enumerate([.19, .12, .5, .2, 0., -1.]):
            values = [.2, .2, 1., .5, 1., 1.]
            values[pos] = bad
            with self.assertRaises(ValueError):
                r.clock_step(values, 0., .2, 1)

    def test_command_and_receipt(self):
        args = (128, "0.05", 1, 2, 6, 20)
        self.assertEqual(len(r.names(20)), 18)
        self.assertTrue(r.names(20).keys().isdisjoint(r.names(125)))
        b = b"FRAME 0\n"
        packed = gzip.compress(b)
        job = dict(args=r.command(args), inputs={"solver": "tag"}, compression="gzip",
                   memory="2Gi", cpu=1, threads=1, resources=["x86_64", "1", "2147483648"],
                   return_code=0, archived_sha256=r.digest(packed), output_sha256=r.digest(b),
                   trailing_lfs_removed=0)
        self.assertEqual(r.packet(packed, job, "tag", args), b)
        for key, value in [("trailing_lfs_removed", 1), ("args", r.command(args[:-1]+(125,))),
                           ("archived_sha256", "bad"), ("return_code", 1), ("cpu", 2)]:
            with self.assertRaises(ValueError):
                r.packet(packed, {**job, key: value}, "tag", args)

    def test_complete_prefix(self):
        earlier = b"RADIAL_V1 20\nFRAME 20 9\nSHELL 0\nEND 9\n"
        full = b"RADIAL_V1 125\nFRAME 20 9\nSHELL 0\nSTEP 10\nEND 900\n"
        self.assertEqual(r.prefix(full, earlier), r.digest(b"FRAME 20 9\nSHELL 0\n"))
        with self.assertRaises(ValueError):
            r.prefix(full.replace(b"SHELL 0", b"SHELL 1"), earlier)
        for text in ["STEP 1 inf", "STEP 1 nan", "STEP 2 0", "STEP 1 1 2"]:
            with self.assertRaises(ValueError):
                r.numbers(text, ["STEP", "1"], 1)


if __name__ == "__main__":
    unittest.main()
