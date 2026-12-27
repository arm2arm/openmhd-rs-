"""Controls for the strain pressure, receipt and profile comparison."""
import gzip
from hashlib import sha256
import unittest

import strain_collision as s
import balance as b
from front import Cell


class Strain(unittest.TestCase):
    def test_patch(self):
        # Three fractional compressions across the seam with unequal widths.
        q = b.strain_pressures([2, 1, 1, 4], [1.5, 0.75, 2.75, 3], 1, 0.5)
        self.assertEqual(q, [0, 0.25/0.875, 0, 4/3.5])
        self.assertEqual(b.pressure(2, 2, 1.5, 1, 0.5, artificial=q[0])[2:], (0., 0., 0.))

    def test_partial(self):
        q = b.strain_pressures([4, 2, 1, 1], [3, 1, 0.5, 3.5], 0.25, 0.25)
        expected = 0.25*(4-1.5*4/3.5)**2/1.5
        self.assertAlmostEqual(q[1], expected)
        pressure, reversible, heat, over, gain = b.pressure(1, 2, 1, 0.25, 0.25, artificial=q[1])
        self.assertAlmostEqual(heat, expected)
        self.assertAlmostEqual(pressure, reversible+over)
        self.assertAlmostEqual(gain, over/(1+reversible))
        self.assertLess(heat, b.pressure(1, 2, 1, 0.25, 0.25)[2])

    def test_periodic(self):
        old = [0.1, 0.2, 0.2, 0.1, 0.1, 0.3]
        new = [0.08, 0.16, 0.11, 0.13, 0.09, 0.43]
        q = b.strain_pressures(old, new, 0.125, 1/16)
        for k in range(len(q)):
            for step in (1, -1):
                def shifted(values):
                    return [values[(k+step*i) % len(q)] for i in range(len(q))]
                self.assertEqual(b.strain_pressures(shifted(old), shifted(new), 0.125, 1/16),
                                 shifted(q))

    def test_domain(self):
        for bad in (0., -1., float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                b.strain_pressures([1, 1, bad], [2, 1, 1], 1, 1)
            with self.assertRaises(ValueError):
                b.strain_pressures([1]*3, [1]*3, 1, bad)
        with self.assertRaises(ValueError):
            b.strain_pressures([1, 1], [1, 1], 0.5, 1)
        with self.assertRaises(ValueError):
            b.pressure(2, 1, 2, 1, 1, artificial=0.1)

    def test_profiles(self):
        def layer(i):
            p = 57/20 if 25 <= i < 39 else 3/5
            return Cell(i/64, (i+1)/64, 1, p, p, 0.)
        points = [layer(i) for i in range(64)]
        exact = s.oscillations(points)
        self.assertEqual(exact["central"]["count"], 24)
        self.assertEqual(exact["plateau"]["count"], 8)
        self.assertAlmostEqual(exact["central"]["variation_error"], 0.)
        points[31] = points[31]._replace(p=57/20+0.125, q=-0.75)
        perturbed = s.oscillations(points)
        self.assertAlmostEqual(perturbed["central"]["variation_error"], 0.25)
        self.assertEqual(perturbed["plateau"]["max_abs_mean_velocity"], 0.75)
        with self.assertRaises(ValueError):
            s.oscillations(points[:16])

    def test_law_identity(self):
        for strain, header in [(False, "COLLISION_V1"), (True, "STRAIN_COLLISION_V1")]:
            raw = f"{header} 64 16 1024\n".encode()
            with self.assertRaisesRegex(ValueError, "header"):
                b.records(raw, 64, 16, strain=not strain)
            with self.assertRaisesRegex(ValueError, "missing frame"):
                b.records(raw, 64, 16, strain=strain)
            packed = gzip.compress(raw, mtime=0)
            verb = "strain-collision" if strain else "collision"
            job = dict(args=["timeout", "1800", "./solver", verb, "64", "16"],
                       inputs={"solver": "a"*64}, cpu=1, threads=1, memory="2Gi",
                       resources=["x86_64", "1", "max 100000", "2147483648"], compression="gzip",
                       trailing_lfs_removed=0, archived_sha256=sha256(packed).hexdigest(),
                       output_sha256=sha256(raw).hexdigest(), return_code=0)
            self.assertEqual(s.original.packet(packed, job, "a"*64, 64, 16, strain=strain), raw.decode())
            with self.assertRaises(ValueError):
                s.original.packet(packed, job, "a"*64, 64, 16, strain=not strain)


if __name__ == "__main__":
    unittest.main()
