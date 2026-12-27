"""Small independent controls for the crossed screen and clock comparison."""

from hashlib import sha256
import unittest

import extent


class Extent(unittest.TestCase):
    def test_extent_scale(self):
        for n in (8, 16, 32):
            for side in (4, 8):
                self.assertEqual(extent.scale("extent", n, side), 1 / n**2)
                self.assertAlmostEqual(extent.scale("volume", n, side)**3,
                                       1 / (n * side**2)**2, places=16)
            self.assertAlmostEqual(extent.scale("volume", n, n), extent.scale("extent", n, n))
        self.assertAlmostEqual(extent.scale("volume", 32, 4), 1 / 64)
        self.assertEqual(len(extent.SPECS), 9)

    def test_extent_records(self):
        rows = []
        for j in range(1, 17):
            rows.extend([("TRANSVERSE", [j, 0.]),
                         ("SOLVE", [j, 1/64, j*1e-12, 1e-9, j, 17-j]),
                         ("EXPAND", [8, j])])

        def measure(data):
            return extent.diagnostics("extent", extent.HOMOGENEOUS, data)

        report = measure(rows)
        self.assertTrue(report["residual_pass"])
        self.assertEqual(report["max_abs_ac"], 16)
        self.assertEqual(report["max_abs_phic"], 16)
        self.assertEqual(report["predictor_residual"], 16e-12)
        with self.assertRaises(ValueError):
            extent.diagnostics("volume", extent.HOMOGENEOUS, rows)
        for data in (rows[:-1], [rows[1], rows[0], *rows[2:]], rows + rows[-3:]):
            with self.assertRaises(ValueError):
                measure(data)
        for index, value in ((0, 2), (1, 1/64 + 2e-14), (2, -1.), (3, float("nan")),
                             (4, -1.), (5, float("inf"))):
            values = rows[1][1].copy()
            values[index] = value
            with self.assertRaises(ValueError):
                measure([rows[0], ("SOLVE", values), *rows[2:]])
        rows[1][1][2] = 1.01e-9
        self.assertFalse(measure(rows)["residual_pass"])

    def test_extent_receipt(self):
        raw = b"example\n"
        binary = "1" * 64
        job = dict(inputs={"solver": binary}, args=["./solver", "extent_alfven_8", "--exact",
                                                   "--nocapture"], return_code=0, cpu=1, threads=1,
                   memory="2Gi", resources=["x86_64", "1", "max 100000", "2147483648"],
                   trailing_lfs_removed=1, archived_sha256=sha256(raw).hexdigest(),
                   output_sha256=sha256(raw + b"\n").hexdigest())

        def verify(**changes):
            extent.receipt({**job, **changes}, binary, "extent_alfven_8", raw)

        verify()
        for change in (dict(threads=2), dict(trailing_lfs_removed=0), dict(return_code=1),
                       dict(archived_sha256="0" * 64), dict(inputs={"solver": "other"}),
                       dict(args=job["args"][:-1]), dict(resources=["x86_64", "1", "", "1"])):
            with self.assertRaises(ValueError):
                verify(**change)
        jobs = {m+"_"+k: dict(name=m+k, args=["./solver", m+"_"+k, "--exact", "--nocapture"])
                for m in extent.METHODS for k in extent.SPECS}
        jobs["control"] = dict(args=["python3", "test_extent.py"])
        meta = dict(binaries=dict(magnetic_expansion=binary), profile="release",
                    codegen_units=16, lto="off", revision="a"*40, runs=jobs)
        self.assertEqual(extent.inventory(meta), binary)
        jobs["duplicate"] = jobs["volume_alfven_8"]
        with self.assertRaises(ValueError):
            extent.inventory(meta)
        del jobs["duplicate"], jobs["volume_alfven_8"]
        with self.assertRaises(ValueError):
            extent.inventory(meta)

    def test_extent_echo(self):
        physical = [("TRANSVERSE", [1, 0.]), ("EXPAND", [8, 1, 0.25]), ("MODE", [0, 1e-5])]
        rows = [physical[0], ("SOLVE", [1, 0.1, 0., 0., 0., 0.]), *physical[1:]]
        self.assertEqual(extent.echo("example", rows, physical), 3)
        for i, (tag, values) in enumerate(physical):
            changed = physical.copy()
            changed[i] = tag, values[:-1] + [values[-1] + 1e-16]
            with self.assertRaises(ValueError):
                extent.echo("example", rows, changed)

    def test_extent_ladders(self):
        # Equality at a factor of two passes. The width pair must use N=16.
        cases = {grid+suffix: dict(joint=error)
                 for suffix, errors in (("", (4., 2., 1., 1.01)),
                                        ("_half_step", (3.9, 2., 1.1, 1.)))
                 for grid, error in zip(extent.GRIDS, errors)}
        normal = extent.ladder(cases, "")
        half = extent.ladder(cases, "_half_step")
        self.assertEqual(normal["varying"], [True, True])
        self.assertFalse(normal["fixed"])
        self.assertEqual(half["varying"], [False, False])
        self.assertTrue(half["fixed"])
        self.assertFalse(normal["passed"] or half["passed"])
        cases["alfven_32_wide"]["joint"] = 1.
        self.assertTrue(extent.ladder(cases, "")["passed"])

    def test_extent_clock(self):
        exact = [[1., 0.], [0., 1.]]
        coarse = (exact, exact)
        for gap, expected in ((9.99e-4, True), (1e-3, False), (1.01e-3, False)):
            fine = ([[1., gap], [-gap/2, 1.]], exact)
            result = extent.clock_change(coarse, fine)
            self.assertEqual(result["passed"], expected)
            self.assertAlmostEqual(result["field"], gap/2)
        with self.assertRaises(ValueError):
            extent.clock_change(coarse, (exact, exact[::-1]))
        diff = extent.time_split.contrast(
            {k: dict(measured=-1., time=2., remaining=-3.) for k in ("q", "field")},
            {k: dict(measured=-4., time=2., remaining=-6.) for k in ("q", "field")})
        self.assertEqual(diff["field"], dict(measured=3., time=0., remaining=3.))


if __name__ == "__main__":
    unittest.main()
