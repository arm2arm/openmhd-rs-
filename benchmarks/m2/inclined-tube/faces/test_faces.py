"""Independent, standard-library controls for the fixed inclined tube comparison."""

import gzip
from hashlib import sha256
import io
from pathlib import Path
import tempfile
import unittest

import faces as f


class Faces(unittest.TestCase):
    def test_jumps(self):
        def cell(rho=4., v=0., b=0., p=16.):
            # Use a nonunit volume and pressure to exercise all conversions.
            m = rho/8
            return (0., 0., 0., 1/8, m, 0., m*v, 0.) + (0.,)*6 + (b, 0., 0., 0., p)
        rows = [cell()]*f.tube.COUNT
        self.assertEqual(f.jumps(rows), (0., 1., 0))
        # A perturbation at the origin meets three neighbours across seams.
        rows[0] = cell(b=1/8)
        self.assertEqual(f.jumps(rows), (1/32, 1., 0))
        rows[0] = cell(v=3/32)
        self.assertEqual(f.jumps(rows), (3/64, .5, 6))
        rows[0] = cell(rho=5.)
        self.assertEqual(f.jumps(rows), (.25, 0., 6))
        rows[0] = cell(p=8.)
        self.assertEqual(f.jumps(rows), (1., 0., 6))
        with self.assertRaises(ValueError):
            f.jumps(rows[:-1])

    def test_jump_records(self):
        def read(tail, saved=None):
            return f.jump_record(io.StringIO("J 65 0 "+tail+"\n"), 65, 0, saved)
        self.assertEqual(read("0.046875 0.5 6 2", (3/64, .5, 6)), (3/64, .5, 6, 2))
        self.assertEqual(read("0 1 0 24576"), (0., 1., 0, 24576))
        for line in ("0 1 0", "nan 1 0 0", "-1 1 0 0", "0 1.1 0 0", "0 1 1 0",
                     "0 1 0.0 0", "0 1 0 -1", "0 1 0 24577", "1 0 24577 0",
                     "1 0 0 0", "0.046875 0.6 6 2", "0 1 0 0 extra"):
            with self.assertRaises(ValueError, msg=line):
                read(line)
        for mismatch in ((.046875, .5, 5), (.046876, .5, 6), (.046875, .5001, 6)):
            with self.assertRaises(ValueError):
                read("0.046875 0.5 6 2", mismatch)

    def test_cyclic(self):
        self.assertEqual(f.previous(0, 0), 0)
        for i in range(f.tube.COUNT):
            self.assertEqual(f.previous(i, 64), f.tube.previous(i, "fixed"))
            self.assertEqual(f.previous(f.previous(i, 512), 512), i)
        self.assertEqual(f.previous(0, 256), f.tube.index(12, 12, 24))
        self.assertEqual(f.previous(f.tube.index(8, 8, 16), 512), 0)
        with self.assertRaises(ValueError):
            f.previous(0, 63)

    def test_gates(self):
        history = [dict(budget=1e-10, mean_over_scale=1e-9)]
        ok = (1., 1., 1e-9, 1e-12, 1e-9)
        self.assertEqual(f.gates(history, [ok])[0], [])
        history.append(dict(budget=1.1e-10, mean_over_scale=1.2e-9))
        failed, stats = f.gates(history, [ok, (1., 0., -1e-16, 1.1e-12, 1.1e-9)])
        self.assertEqual(set(failed), {"budget", "sampled mean", "positivity", "mean field",
                                       "geometric conservation", "projection"})
        self.assertEqual(stats["count"], 2)
        self.assertEqual(stats["min_pressure"], 0.)

    def test_receipt(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            raw = b"native bytes\n"
            packed = gzip.compress(raw, mtime=0)
            name = path/"cold-64.txt.gz"
            name.write_bytes(packed)
            binary = "b"*64
            run = dict(args=["timeout", "5400", "./solver", "faces", "cold", "64", "4"],
                       inputs={"solver": binary}, cpu=4, threads=4, memory="8Gi",
                       resources=["x86_64", "1", "max 100000", "8589934592"],
                       return_code=0, compression="gzip", trailing_lfs_removed=1,
                       archived_sha256=sha256(packed).hexdigest(),
                       output_sha256=sha256(raw+b"\n").hexdigest())
            self.assertEqual(f.receipt(path, "cold", 64, run, binary), raw)
            for change in (dict(threads=1), dict(inputs={"solver": "other"}), dict(args=[]),
                           dict(trailing_lfs_removed=0), dict(return_code=1), dict(memory="1Gi")):
                with self.assertRaises(ValueError):
                    f.receipt(path, "cold", 64, dict(run, **change), binary)
            name.write_bytes(packed+b"garbage")
            with self.assertRaises(ValueError):
                f.receipt(path, "cold", 64, run, binary)

    def test_prefix(self):
        cells = b"C 1\n"*f.tube.COUNT
        body = b"FRAME 0\n"+cells+b"S\nJ\nS\nJ\n"*64+b"FRAME 64\n"+cells
        short = b"64\n"+body+b"END 64\n"
        long = b"512\n"+body+b"S\nJ\nEND 512\n"
        self.assertEqual(f.prefix(short), sha256(body).hexdigest())
        self.assertEqual(f.prefix(short), f.prefix(long))
        self.assertNotEqual(f.prefix(short), f.prefix(long.replace(b"J\n", b"J \n", 1)))
        with self.assertRaises(ValueError):
            f.prefix(b"64\n"+body[:-1])

    def test_readings(self):
        figure = {k: dict(readings=[dict(time=.5, estimate=.25, reading_range=[.125, .375])])
                  for k in f.PANELS}
        sample = dict(time=.5, energy_over_initial=.5, mean_abs_axial_over_initial_rms=.125)
        result = f.readings(sample, figure)
        self.assertEqual(result[f.PANELS[0]]["difference"], .25)
        self.assertEqual(result[f.PANELS[0]]["difference_range"], [.125, .375])
        self.assertEqual(result[f.PANELS[1]]["difference"], -.125)
        with self.assertRaises(ValueError):
            f.readings(dict(sample, time=.375), figure)

    def test_stream(self):
        # A stationary copy of a synthetic initial field checks parsing and
        # reductions only. The cyclic translation error should be nonzero.
        t = f.tube
        rows, lines = [], []
        for i in range(t.COUNT):
            x = tuple((k+.5)/t.N for k in t.position(i))
            a, b = t.source(*x)
            e = 1/(t.GAMMA-1) + .5*sum(u*u for u in t.FLOW+b)
            row = (*x, t.VOLUME, t.VOLUME, *(u*t.VOLUME for u in t.FLOW),
                   e*t.VOLUME, *a, *b, 0., 0., 0., 1.)
            rows.append(row)
            lines.append(f"C {i} "+" ".join(map(str, row))+"\n")
        cells = "".join(lines)
        stages, body = {}, []
        jump, low, count = f.jumps(rows)
        for i in range(1, 65):
            for stage in range(2):
                stages[i, stage] = (1., 1., 0., 0., 0.)
                body.append(f"S {i} {stage} 1 1 0 0 0\nJ {i} {stage} {jump} {low} {count} {stage}\n")
        raw = (f"INCLINED_FACES_V1 drift 16 64 {t.DT}\nFRAME 0 0\n"+cells+"".join(body)
               +"FRAME 64 0.0625\n"+cells+"END 64\n").encode()
        figure = {k: dict(readings=[dict(time=1/16, estimate=.25, reading_range=[.2, .3])])
                  for k in f.PANELS}
        legacy = ({0: rows, 64: rows}, stages)
        report = f.read_case(raw, "drift", 64, legacy, figure)
        self.assertEqual(report["failed"], [])
        self.assertEqual(report["stages"]["sum_fallbacks"], 64)
        self.assertEqual(report["stages"]["max_fallbacks"], 1)
        self.assertEqual(report["history"][-1]["energy_over_initial"], 1.)
        self.assertGreater(report["history"][-1]["translated_initial_vector_l1_over_scale"], 0.)
        stages[64, 1] = (1., .99, 0., 0., 0.)
        changed = f.read_case(raw, "drift", 64, legacy, figure)
        self.assertEqual(changed["failed"], ["archived Drift trajectory"])
        with self.assertRaises(ValueError):
            f.read_case(raw+b"extra", "drift", 64, legacy, figure)


if __name__ == "__main__":
    unittest.main()
