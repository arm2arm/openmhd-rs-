"""Synthetic dyadic clock, receipt and physical-account controls. No simulation inputs."""
import gzip
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

import dyadic as d


SHA = "a"*64
SAMPLE = dict(t=0., rho_min=.8, rho_max=1.2)


def stage(k, j, t, dt, signal=100., low=.8, high=1.2):
    time = t + (0., dt, dt/2)[j-1]
    shift = (-1.5*time) % 1.
    conductance = .12*((1-shift)+shift+1-shift*(1-shift))
    transport = 256*(.004*high+conductance)/low
    return f"LIMIT {k} {j} {time} 31 {signal} {transport} {low} {high} {conductance}\n"


def trial(clock, status="ok", count=3, witness=SHA):
    k, t, dt = clock.steps+1, clock.t, clock.dt
    hashes = "- -" if status == "ok" else f"{witness} {witness}"
    lines = [f"TRY {k} {dt} {status} {count} {hashes}\n"]
    for j in range(1, count+1):
        signal = 1/dt if status == "face" and j == count else 100.
        low = 0.1*dt if status == "transport" and j == count else .8
        lines.append(stage(k, j, t, dt, signal, low))
    return lines


def attempt(clock, lines, target=1/16):
    it = iter(lines)
    clock.attempt(lambda: next(it, ""), target, SAMPLE)


def physical(t, steps):
    r = dict.fromkeys(d.o.COLUMNS, 0.)
    r.update(t=t, steps=steps, density=1., pressure=.045, alpha=1/90, q=.5,
             rho_min=.8, rho_max=1.2, p_min=.045, p_max=.045, viscous=.0015, cooled=.00225*t)
    return r


def record(r):
    return "ROW " + " ".join(str(r[k]) for k in d.o.COLUMNS)


class Dyadic(unittest.TestCase):
    def test_rates(self):
        for j in (1, 2, 3):
            for dt in (1/256, 1/512, 1/65536):
                line = stage(39, j, 1., dt)
                r, errors = d.stage(line.split(), 39, j, 1., dt, 2.)
                self.assertEqual(r["verdict"], "ok")
                self.assertAlmostEqual(r["total"], dt*(100+r["viscous"]+r["thermal"]))
                self.assertLess(max(errors.values()), 1e-14)
                if j == 1:
                    self.assertAlmostEqual(r["conductance"], .21)
                    self.assertAlmostEqual(r["viscous"], .006*256)
        self.assertEqual(d.verdict(.8, .91), "face")
        self.assertEqual(d.verdict(.92, 1.01), "transport")
        for endpoints in ((.8, .9), (.9, 1.), (.1, .9+1e-14)):
            with self.assertRaises(ValueError):
                d.verdict(*endpoints)
        for index, value in ((3, ".1"), (4, "16384"), (5, "nan"), (6, ".9"), (7, "0"), (9, ".3")):
            parts = stage(1, 1, 0., 1/256).split()
            parts[index] = value
            with self.assertRaises(ValueError):
                d.stage(parts, 1, 1, 0., 1/256, 2.)

    def test_clock(self):
        c = d.Clock(256, 2.)
        attempt(c, trial(c))
        attempt(c, trial(c, "face", 2))
        self.assertEqual((c.t, c.dt, c.steps), (1/256, 1/512, 1))
        attempt(c, trial(c, "transport", 3))
        self.assertEqual(c.dt, 1/1024)
        attempt(c, trial(c))
        self.assertEqual((c.t, c.steps, c.dt), (5/1024, 2, 1/1024))
        self.assertEqual(c.evaluations, 11)
        self.assertLess(c.peak_cost["total"], .9)
        self.assertEqual([r["stage"] for r in c.rejections], [2, 3])
        ok = trial(c)
        for broken in (ok[1:], ok[:-1], [ok[0], ok[2], ok[1], ok[3]],
                       [ok[0].replace("TRY 3", "TRY 4"), *ok[1:]], trial(d.Clock(512, 2.))):
            with self.assertRaises(ValueError):
                attempt(c, broken)
        with self.assertRaises(ValueError):
            attempt(c, ok, c.t+c.dt/2)
        with self.assertRaises(ValueError):
            c.baseline("g2", "lead")
        with self.assertRaises(ValueError):
            c.baseline("g2", "axis")
        for level in range(6):
            attempt(c, trial(c, "face", 1))
        self.assertEqual(c.dt, 2**-16)
        with self.assertRaises(ValueError):
            attempt(c, trial(c, "face", 1))

    def test_rollback(self):
        c = d.Clock(256, 2.)
        bad = trial(c, "face", 2)
        for header in (bad[0].replace(SHA, "f"*64, 1), bad[0].replace(SHA, "-"),
                       bad[0].replace("face", "transport"), bad[0].replace("2 ", "3 ", 1)):
            with self.assertRaises(ValueError):
                attempt(c, [header, *bad[1:]])
        with self.assertRaises(ValueError):
            attempt(c, [bad[0], stage(1, 1, 0., c.dt, signal=300), bad[2]])
        attempt(c, bad)
        with self.assertRaises(ValueError):
            attempt(c, trial(c, "transport", 2, "c"*64))
        attempt(c, trial(c))
        self.assertEqual(c.steps, 1)

    def test_samples(self):
        c = d.Clock(512, 2.)
        rows = []
        first = physical(0., 0)
        d.sample(record(first), 0, c, rows, [first])
        for _ in range(32):
            attempt(c, trial(c))
        r = physical(1/16, 32)
        for change in (dict(steps=16), dict(t=.1), dict(mean_b=.1), dict(blend_work=1.)):
            with self.assertRaises(ValueError):
                d.sample(record({**r, **change}), 1, c, rows, [])
        with self.assertRaises(ValueError):
            d.sample(record(r), 1, c, rows, [first, {**r, "variance": .1}])
        d.sample(record(r), 1, c, rows, [])
        self.assertEqual(rows[-1]["steps"], 32)
        rows = [physical(i/16, i*32) for i in range(97)]
        a = d.windows(rows, 2., 6)
        self.assertTrue(all(w["passed"] for w in a.values()))
        rows[-1]["kinetic"] = .01
        rows[-1]["q"] = .6
        b = d.windows(rows, 2., 6)
        self.assertEqual(len(b), 7)
        self.assertFalse(b["5-6"]["passed"])
        self.assertTrue(b["4-5"]["passed"])
        self.assertGreater(d.difference(a, b)["0-6"]["q"], 0.)

    def test_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            data = b"sample\n"
            packed = gzip.compress(data, mtime=0)
            (directory/"g2-axis-256-6.txt.gz").write_bytes(packed)
            job = dict(args="timeout 5400 ./solver dyadic g2 axis 256 6".split(),
                       cpu=1, threads=1, memory="2Gi", inputs={"solver": SHA}, return_code=0,
                       compression="gzip", trailing_lfs_removed=0,
                       archived_sha256=sha256(packed).hexdigest(), output_sha256=sha256(data).hexdigest())

            def load(**changes):
                return list(d.packet(directory, {**job, **changes}, SHA, "g2", "axis", 256, 6))

            self.assertEqual(load(), ["sample\n"])
            for change in (dict(output_sha256=SHA), dict(archived_sha256=SHA), dict(trailing_lfs_removed=1),
                           dict(threads=2), dict(return_code=1), dict(args=job["args"][:-1])):
                with self.assertRaises(ValueError):
                    load(**change)
        current = iter([f"SHEET_DYADIC_V1 g2 axis 256 12 {SHA}\n", "COLUMNS new\n"])
        prior = iter([f"SHEET_DYADIC_V1 g2 axis 256 6 {SHA}\n", "COLUMNS old\n"])
        with self.assertRaisesRegex(ValueError, "changed shorter history"):
            d.read(current, "g2", "axis", 256, 12, SHA, [], prior)
        for lines in ([], ["COMPLETE other"], [f"COMPLETE {SHA}", "extra"]):
            with self.assertRaises(ValueError):
                d.finish(iter(lines), SHA)


if __name__ == "__main__":
    unittest.main()
