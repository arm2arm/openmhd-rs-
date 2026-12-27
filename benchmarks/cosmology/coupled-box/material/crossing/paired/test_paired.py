"""Independent paired-law and release-reader controls. Standard library only."""
import gzip
from hashlib import sha256
import math
from pathlib import Path
import tempfile
import unittest

import paired as p
from support import ALPHA, decompose, m, pair, stress, windows


def cell(h, mass=1., internal=1.):
    rho, pg = mass/h, ALPHA*internal/h
    return m.Gas(0., 0., h, mass, rho, pg, pg/rho**m.GAMMA, internal, 0., 0., 0., 0., 0.)


def fixture(end, extra=b"", head=p.TAG, label=b"initial"):
    count = 2*end
    return (head+f" 128 384 {count} model\n".encode()+label+b"\nSTEP 1 data\n"
            +extra+f"END {count}\n".encode())


def receipt(raw, end=98):
    blob = gzip.compress(raw[:-1], mtime=0)
    return blob, dict(inputs={"solver": p.BINARY}, args=p.command(384, end), cpu=1, threads=1,
                      group="pac27r"+str(end), return_code=0, memory="2Gi", compression="gzip",
                      resources=["x86_64", "1", "max 100000", "2147483648"], trailing_lfs_removed=1,
                      archived_sha256=sha256(blob).hexdigest(), output_sha256=sha256(raw).hexdigest())


class Paired(unittest.TestCase):
    def test_proportional_compression(self):
        for fraction in (.125, .5, .875):
            before = [cell(x, 2*x) for x in (fraction, 1-fraction)]
            after = [cell(.75*u.h, u.m) for u in before]
            add, row = pair(before, after, .5)
            expected = 2/(1+.75**ALPHA)*2/.875*.5**2
            for value in add:
                self.assertAlmostEqual(value, expected)
            self.assertAlmostEqual(row["parent"], .25*expected)
            self.assertAlmostEqual(row["parent"], row["excess"])

    def test_mixed_and_reversed_labels(self):
        old = [cell(.5), cell(.5, 2.)]
        new = [cell(.25), cell(.625, 2.)]
        add, row = pair(old, new, .2)
        self.assertEqual(row["mixed"], 1)
        self.assertGreater(add[0], 0.)
        self.assertEqual(add[1], 0.)
        self.assertEqual((add[::-1], row), pair(old[::-1], new[::-1], .2))
        self.assertAlmostEqual(row["source"], ALPHA*(.875/3)**ALPHA*row["parent"])
        self.assertNotEqual(row["parent"], row["excess"])
        add, row = pair(new, old, .2)
        self.assertEqual((add, row["suppressed"]), ([0., 0.], 1))

    def test_small_compression_and_cancellation(self):
        first = [cell(.5), cell(.5)]
        for last in ([cell(.25), cell(.75)], first):
            self.assertEqual(pair(first, last, 1.)[0], [0., 0.])
        last = [cell(.5-2**-54), cell(.5)]
        self.assertEqual(last[0].h+last[1].h, 1.)
        add, _ = pair(first, last, 1.)
        self.assertGreater(add[0], 0.)
        self.assertEqual(add[1], 0.)

    def test_measured_entropy_and_work(self):
        old = [cell(.5), cell(.25, 2.)]
        new = [cell(.375), cell(.125, 2.)]
        add, _ = pair(old, new, .5)
        for i, (u, v) in enumerate(zip(old, new)):
            energy = u.internal*(u.h/v.h)**ALPHA+add[i]*(u.h-v.h)
            new[i] = cell(v.h, u.m, energy)
        terms, row = stress(old, new, .5, live=True)
        self.assertLess(row["max_identity_error"], 1e-14)
        for u, v, term in zip(old, new, terms):
            p.r.stream.layer(u, v, .5, terms=term)
        new[0] = cell(.375, internal=new[0].internal*1.001)
        with self.assertRaisesRegex(ValueError, "measured paired entropy"):
            stress(old, new, .5, live=True)

    def test_invalid_inputs(self):
        old = [cell(.25), cell(.75)]
        for new, d in ((old, 0.), (old, math.inf), (old[:1], 1.),
                       ([cell(.25), cell(.5, 2.)], 1.), ([old[0]._replace(h=-1.), cell(1.)], 1.)):
            with self.assertRaises(ValueError):
                pair(old, new, d)
        with self.assertRaises(ValueError):
            stress(old[:1], old[:1], .5, live=False)

    def test_signed_windows(self):
        self.assertEqual(windows(98), [(0, 196)])
        self.assertEqual(windows(128), [(0, 196), (196, 197), (197, 256)])
        self.assertEqual(windows(192)[-2:], [(197, 384), (288, 384)])
        result = decompose(2., 4., 1., 1.5)
        self.assertEqual(result["changes"], dict(direct_support=2., live_response=-3., remaining=.5))
        self.assertEqual(result["target"], -.5)
        self.assertNotIn("remaining", decompose(2., 4., 1.)["changes"])
        with self.assertRaises(ValueError):
            decompose(1., math.inf, 2.)

    def test_native_packet(self):
        raw = fixture(98)
        blob, job = receipt(raw)
        self.assertEqual(p.packet(blob, job, 384, 98), raw)
        for mutation in (dict(cpu=True), dict(threads=2), dict(inputs={"solver": "f"*64}),
                         dict(args=p.command(768, 98)), dict(output_sha256="b"*64),
                         dict(trailing_lfs_removed=0), dict(archived_sha256="c"*64)):
            with self.assertRaises(ValueError):
                p.packet(blob, dict(job, **mutation), 384, 98)
        with self.assertRaises(ValueError):
            p.packet(*receipt(fixture(98, head=b"STREAM_V1")), 384, 98)

    def test_chain_and_opening(self):
        smooth = fixture(98, head=b"MATERIAL_V1")
        prior = {98: dict(cases={p.key(384, 98): dict(initial_sha256=sha256(b"initial\n").hexdigest(),
                                                     prefix_sha256={})})}
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            jobs = {}
            def save(end, **kwargs):
                blob, jobs[p.key(384, end)] = receipt(fixture(end, **kwargs), end)
                (directory/(p.key(384, end)+".txt.gz")).write_bytes(blob)
            save(98)
            save(128, extra=b"STEP 197 data\n")
            args = directory, dict(runs=jobs), 384, 128, smooth, prior
            self.assertEqual(set(p.release(*args)[2]), {"98"})
            save(128, extra=b"STEP 198 data\n")
            with self.assertRaisesRegex(ValueError, "prefix"):
                p.release(*args)
            save(128, label=b"altered", extra=b"STEP 197 data\n")
            with self.assertRaisesRegex(ValueError, "initialization"):
                p.release(*args)

    def test_staged_inventory(self):
        jobs = {p.key(clock, 98): {} for clock in p.r.CLOCKS}
        meta = dict(revision=p.SOURCE, binaries={"sheet-force": p.BINARY}, profile="release",
                    codegen_units=16, lto="off", runs=jobs)
        files = [k+".txt.gz" for k in jobs]
        p.inventory(meta, files, 98)
        for end, names in ((128, files), (98, files[:-1]), (98, files+["foreign"])):
            with self.assertRaises(ValueError):
                p.inventory(meta, names, end)
        with self.assertRaises(ValueError):
            p.inventory(dict(meta, revision="a"*40), files, 98)


if __name__ == "__main__":
    unittest.main()
