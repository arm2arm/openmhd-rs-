"""Run one square reader control per workflow."""
import gzip
from hashlib import sha256
import math
from pathlib import Path
import tempfile
import unittest

import square as s


def native(root, n=192, ny=192):
    binary = "b"*64
    key = "g2-axis-512-6-192"
    body = (f"SHEET_SQUARE_V1 g2 axis 512 6 {n} {ny} {binary}\n"
            f"COMPLETE {'0'*64}\n").encode()
    blob = gzip.compress(body, mtime=0)
    (root/(key+".txt.gz")).write_bytes(blob)
    return dict(cpu=1, threads=1, memory="4Gi", return_code=0, group="sqf27r6",
                name=f"om26-sqf27r6-{key}.1", args=s.command("g2", 512, 6, 192),
                inputs={"solver": binary}, trailing_lfs_removed=1, compression="gzip",
                archived_sha256=sha256(blob).hexdigest(), output_sha256=sha256(body+b"\n").hexdigest())


class Square(unittest.TestCase):
    def test_inventory(self):
        for end in (6, 12, 18):
            items = s.inventory(end)
            self.assertEqual(len(items), 2*end)
            for key, args in items.items():
                self.assertEqual(key, s.label(*args))
                self.assertEqual(s.command(*args)[3:6], ["square", args[0], "axis"])
        for args in [("g2", 256, 6, 128), ("g53", 512, 18, 32), ("g2", 512, 24, 192)]:
            self.assertRaises(ValueError, s.label, *args)

    def test_receipt(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            def read(job):
                return list(s.packet(folder, job, "b"*64, "g2", 512, 6, 192))
            job = native(folder)
            self.assertEqual(len(read(job)), 2)
            for k, v in (("cpu", True), ("threads", 2), ("memory", "2Gi"), ("return_code", 1),
                         ("trailing_lfs_removed", 0), ("input", None), ("archived_sha256", "0"*64),
                         ("output_sha256", "0"*64), ("name", job["name"]+"1"), ("group", "sqf27r12"),
                         ("args", s.command("g2", 512, 6, 256))):
                bad = dict(job)
                if k == "input":
                    bad["inputs"] = {"solver": "c"*64}
                else:
                    bad[k] = v
                self.assertRaises(ValueError, read, bad)
            self.assertRaises(ValueError, read, native(folder, ny=6))

    def test_complete_comparison(self):
        def match(a, b):
            return list(s.identical(iter(["new", *a]), iter(["old", *b]), "new", "old"))
        self.assertEqual(match(["ROW", "END"], ["ROW", "END"]), ["new", "ROW", "END"])
        for changed in ([], ["A", "B"], ["B"]):
            self.assertRaises(ValueError, match, ["A"], changed)
            self.assertRaises(ValueError, match, changed, ["A"])

    def test_dyadic_clocks(self):
        self.assertRaises(ValueError, s.d.Clock, 1024, 2.)
        self.assertRaises(ValueError, s.d.Clock, 256, 2., square=192)
        self.assertEqual(s.d.Clock(1024, 2., square=256).dt, 1/1024)
        a = [0., .5, .75, 1.]
        b = [0., .25, .5, .75, 1.]
        self.assertEqual(s.compare_clocks(a, b), dict(same_dt_duration=.5, identical=False))
        self.assertEqual(s.compare_clocks(a, a), dict(same_dt_duration=1., identical=True))
        self.assertRaises(ValueError, s.compare_clocks, a, b[:-1])
        self.assertRaises(ValueError, s.compare_clocks, a, [0., .5, .5, 1.])

    def test_transport_spacing(self):
        for n in s.SIZES:
            rate = (4*s.o.cooled.NU+4*s.o.cooled.CHI)*(n/8)**2
            fields = f"LIMIT 1 1 0 {n*n-1} 40 {rate} 1 1 {4*s.o.cooled.CHI}".split()
            def read(size):
                return s.d.stage(fields, 1, 1, 0., 1/1024, 2., n=size)[0]
            self.assertEqual(read(n)["verdict"], "ok")
            self.assertRaises(ValueError, read, n+2)
            fields[4] = str(n*n)
            self.assertRaises(ValueError, read, n)

    def test_fourier_shear_alias(self):
        n = 12
        # The label harmonic (4,1) winds to (-5,1) at phase 3.
        rho = [1+.25*math.cos(math.tau*(4*i+j)/n) for j in range(n) for i in range(n)]
        phi, stress = s.o.gravity(rho, n, 3)
        k = math.tau/s.o.L
        norm = k*math.sqrt(26)
        power = math.pi*s.o.G*.25**2/2
        self.assertAlmostEqual(phi, -power/norm, 13)
        self.assertAlmostEqual(stress, -5*k*k*power/norm**3, 13)
        self.assertRaises(ValueError, s.o.reconstruct, [(1., 0., 0., 0., 1.)], 2., 0, n)

    def test_profile_weights(self):
        n, h = 128, 1/16
        cells = []
        for i in range(n):
            rho = 1. if i%2 == 0 else 3.
            u, v = rho, 2.-1.5*((i+.5)*h-4.)
            mass = rho*h*h
            cells.append((mass, mass*u, mass*v, 0., 2*h*h+.5*mass*(u*u+v*v)))
        r = s.profile(cells*n, 2., n)
        for k, expected in zip(s.FIELDS, (2., 2., 2.5, 2., 0.)):
            self.assertEqual(r["profiles"][k], [expected]*64)
        self.assertEqual(r["metrics"]["fraction_1_8"], 1/64)
        self.assertEqual(r["metrics"]["half_contrast_width"], h)

    def test_periodic_physical_bands(self):
        data = []
        for n in s.SIZES:
            h, q = 8/n, n//64
            row = []
            for i in range(n):
                rho = 3 if i < q-1 or i == n-1 else 1
                row.append((rho*h*h, 0., 0., 0., h*h))
            report = s.profile(row*n, 2., n)
            metrics = report["metrics"]
            self.assertAlmostEqual(metrics["fraction_1_8"], 3/66)
            self.assertAlmostEqual(metrics["fraction_1_4"], 4/66)
            self.assertAlmostEqual(metrics["fraction_1_2"], 6/66)
            self.assertAlmostEqual(metrics["half_contrast_width"], 1/8)
            data.append(report)
        diff = s.compare(data[1], data[0])
        self.assertAlmostEqual(diff["signed"]["half_contrast_width"], 0.)
        self.assertGreater(diff["absolute"]["density"]["maximum"], 0.)
        data[0]["profiles"]["w"].pop()
        self.assertRaises(ValueError, s.compare, data[1], data[0])


if __name__ == "__main__":
    unittest.main()
