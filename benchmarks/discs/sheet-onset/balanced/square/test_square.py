"""Run one square reader control per workflow."""
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import tempfile
import unittest

import square as s


def native(root, n=192, ny=192, key="g2-axis-512-6-192"):
    binary = "b"*64
    group = "sqf29r6" if key in s.AGAIN else "sqf27r6"
    body = (f"SHEET_SQUARE_V1 g2 axis 512 6 {n} {ny} {binary}\n"
            f"COMPLETE {'0'*64}\n").encode()
    blob = gzip.compress(body, mtime=0)
    (root/(key+".txt.gz")).write_bytes(blob)
    return dict(cpu=1, threads=1, memory="4Gi", return_code=0, group=group,
                name=f"om26-{group}-{key}.1", args=s.command("g2", 512, 6, int(key[-3:])),
                inputs={"solver": binary}, trailing_lfs_removed=0, compression="gzip",
                archived_sha256=sha256(blob).hexdigest(), output_sha256=sha256(body).hexdigest())


class Square(unittest.TestCase):
    def test_build_bound_records(self):
        def lines(tag, digit, count):
            yield tag
            yield f"TRY 1 0.001 face 1 {digit*64} {digit*64}\n"
            for i in range(count):
                digest = digit*63+str(i)
                yield "CELL 1 2 3 4 5\n"
                yield f"CHECKPOINT {digest}\n"
            yield f"COMPLETE {digest}\n"

        for n in (1, 2, 3):
            result = {}
            a, v = list(lines("new", "a", n)), list(lines("old", "b", n))
            self.assertRaises(ValueError, list, s.identical(iter(a), iter(v), "new", "old"))
            self.assertEqual(list(s.identical(iter(a), iter(v), "new", "old",
                                              end=n*6, report=result)), a)
            self.assertEqual(result["differing_digests"], dict(TRY=1, CHECKPOINT=n, COMPLETE=1))
            self.assertFalse(result["literal_records_equal"])
            self.assertTrue(result["physical_records_equal"])
            self.assertEqual(result["first_difference"], dict(line=2, marker="TRY"))
            result = {}
            list(s.identical(iter(a), iter(a), "new", "new", end=6*n, report=result))
            self.assertTrue(result["literal_records_equal"])

    def test_reject_invalid_build_evidence(self):
        h, j = "1"*64, "2"*64
        trial = f"TRY 1 0.001 transport 2 {h} {h}\n"
        line = "FINE 0.00\n"
        point, done = f"CHECKPOINT {h}\n", f"COMPLETE {h}\n"
        reference = [trial, trial, line, point, done]
        def check(a, v, t=6):
            list(s.identical(iter(["a", *a]), iter(["v", *v]), "a", "v", end=t, report={}))
        for idx, wrong in ((0, trial.replace(h, j, 1)), (1, trial.replace(h, j)),
                           (2, "FINE 0.0\n"), (3, "CHECKPOINT malformed\n"), (4, f"COMPLETE {j}\n")):
            broken = reference.copy()
            broken[idx] = wrong
            self.assertRaises(ValueError, check, broken, reference)
            self.assertRaises(ValueError, check, reference, broken)
        self.assertRaises(ValueError, check, reference[:-1], reference[:-1])
        self.assertRaises(ValueError, check, reference+[line], reference+[line])
        self.assertRaises(ValueError, check, reference, reference, 12)
        self.assertRaises(ValueError, check, [point, point, done], [point, point, done], 12)

    def test_launch_binding(self):
        binary = "b"*64
        submitted = {k: dict(name=k, args=s.command(*args), threads=1, cpu=1, inputs={"solver": binary},
                             memory="4Gi", command_sha256="a"*64, image_sha256="c"*64, created_utc="t")
                     for k, args in s.inventory(6).items()}
        jobs = {k: dict(v, resources=["x86_64", "1", "max 100000", "4294967296"])
                for k, v in submitted.items()}
        meta = dict(revision="1"*40, profile="release", lto="off", codegen_units=16,
                    binaries={"sheet-onset": binary}, runs=jobs)
        launch = dict(runs=submitted, binary=binary, revision=meta["revision"],
                      prior=s.BASELINE, report=s.RELEASE)
        s.bind(meta, launch, 6)
        for k in ("revision", "binary", "prior", "report"):
            self.assertRaises(ValueError, s.bind, meta, dict(launch, **{k: "bad"}), 6)
        key = next(iter(jobs))
        for k in ("args", "threads", "image_sha256", "command_sha256", "resources"):
            changed = dict(jobs)
            changed[key] = dict(jobs[key], **{k: "bad"})
            self.assertRaises(ValueError, s.bind, dict(meta, runs=changed), launch, 6)

    def test_resubmission(self):
        raw = (s.BASE/"square"/"launch-6.json").read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), s.FIRST_LAUNCH)
        launch = json.loads(raw)
        changed = s.resubmitted(launch)
        self.assertEqual({k for k in launch["runs"] if changed["runs"][k] != launch["runs"][k]},
                         set(s.AGAIN))
        for key, group in s.AGAIN.items():
            old, new = launch["runs"][key], changed["runs"][key]
            self.assertEqual(new, dict(old, name=f"om26-{group}-{key}.1"))
            for k in ("name", "args", "command_sha256", "image_sha256", "memory", "cpu"):
                runs = dict(launch["runs"], **{key: dict(old, **{k: "bad"})})
                self.assertRaises(ValueError, s.resubmitted, dict(launch, runs=runs))

    def test_only_the_replacement_is_read(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            for n, group, other in ((256, "sqf29r6", "sqf27r6"), (192, "sqf27r6", "sqf29r6")):
                key, binary = f"g2-axis-512-6-{n}", "b"*64
                job = native(folder, n, n, key)
                read = lambda j: list(s.packet(folder, j, binary, "g2", 512, 6, n))
                self.assertEqual(job["group"], group)
                self.assertEqual(len(read(job)), 2)
                self.assertRaises(ValueError, read,
                                  dict(job, group=other, name=f"om26-{other}-{key}.1"))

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
                         ("trailing_lfs_removed", 1), ("input", None), ("archived_sha256", "0"*64),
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
