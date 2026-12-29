"""Controls for the strain law and the release reader. One method per workflow."""
import copy
import gzip
from hashlib import sha256
from types import SimpleNamespace
import unittest

import strain as s
from paired import m

ALPHA = m.GAMMA-1


def cell(h, mass=1., internal=1.):
    rho, p = mass/h, ALPHA*internal/h
    return m.Gas(0., 0., h, mass, rho, p, p/rho**m.GAMMA, internal, 0., 0., 0., 0., 0.)


def native(n=64, clock=384, end=98, tag=s.TAG):
    count = end*clock//192
    raw = tag+f" {n} {clock} {count} model\nbody\nEND {count}\n".encode()
    blob = gzip.compress(raw, mtime=0)
    name = s.key(n, clock, end)
    return blob, dict(name=f"om26-sst29r{end}-{name}.1", group=f"sst29r{end}", inputs={"solver": "b"*64},
                      args=["timeout", "1800", "./solver", "strain", str(n), str(clock), str(end)],
                      return_code=0, cpu=1, threads=1, memory="2Gi", compression="gzip", trailing_lfs_removed=0,
                      resources=["x86_64", "1", "max 100000", "2147483648"],
                      archived_sha256=sha256(blob).hexdigest(), output_sha256=sha256(raw).hexdigest())


class Strain(unittest.TestCase):
    def test_law(self):
        # A common strain rate gives no heat for any masses and widths.
        old = [cell(1., .5), cell(2., 3.), cell(.5), cell(4., 2.)]
        for heat in (t[1] for t in s.stress(old, [cell(.75*u.h, u.m) for u in old], .25)):
            self.assertLess(heat, 1e-28)
        # A single closing layer keeps the full local pressure.
        new = [old[0], cell(1.5, 3.), *old[2:]]
        for i, (u, v, term) in enumerate(zip(old, new, s.stress(old, new, .25))):
            for x, y in zip(term, s.stream.pressure(u, v, .25)):
                self.assertAlmostEqual(x, y, places=13)
            self.assertEqual(term[1] > 0, i == 1)
        # Neighbours that close more slowly remove part of the speed.
        old, new = [cell(1.)]*4, [cell(.9), cell(.6), cell(.8), cell(1.2)]
        speed = s.speeds(old, new, .5)
        self.assertAlmostEqual(speed[1], .8-.8*(.2/.95))
        self.assertAlmostEqual(speed[0], .2)
        self.assertAlmostEqual(speed[2], .4)
        self.assertEqual(speed[3], 0.)
        self.assertEqual(s.speeds(old[::-1], new[::-1], .5), speed[::-1])
        self.assertEqual(s.speeds(old, new[1:]+new[:1], .5), speed[1:]+speed[:1])

    def test_oscillation(self):
        def state(p):
            return SimpleNamespace(gas=[SimpleNamespace(p=x) for x in p])
        self.assertEqual(s.oscillation(state([1., 2., 5., 3.])), 1.)
        self.assertEqual(s.oscillation(state([3., 1., 2., 5.])), 1.)
        self.assertEqual(s.oscillation(state([1., 4., 3., 5.])), 1.25)

    def test_packet(self):
        blob, job = native()
        self.assertTrue(s.packet(blob, job, "b"*64, 64, 384, 98).startswith(b"STREAM_V1 64 384 196 "))
        for change in (dict(group="sst29r128"), dict(return_code=1), dict(threads=2), dict(memory="1Gi"),
                       dict(args=job["args"][:-1]+["128"]), dict(output_sha256="0"*64),
                       dict(archived_sha256="0"*64), dict(inputs={"solver": "c"*64})):
            self.assertRaises(ValueError, s.packet, blob, dict(job, **change), "b"*64, 64, 384, 98)
        blob, job = native(tag=b"STREAM_V1")
        self.assertRaises(ValueError, s.packet, blob, job, "b"*64, 64, 384, 98)
        for case in ((16, 384, 128), (64, 768, 98), (128, 192, 98), (64, 384, 48)):
            self.assertRaises(ValueError, s.key, *case)

    def test_inventory(self):
        first = [s.key(n, k, 98) for n, k in s.cases(98)]
        second = first+[s.key(n, k, 128) for n, k in s.cases(128)]
        meta = dict(binaries={"sheet-force": "b"*64}, revision="a"*40, profile="release", codegen_units=16,
                    lto="off")
        for names, through in ((first, 98), (second, 98), (second, 128)):
            files = [k+".txt.gz" for k in names]
            self.assertEqual(s.inventory(dict(meta, runs=dict.fromkeys(names)), files, through), "b"*64)
            self.assertRaises(ValueError, s.inventory, dict(meta, runs=dict.fromkeys(names[1:])), files[1:],
                              through)
        self.assertRaises(ValueError, s.inventory, dict(meta, runs=dict.fromkeys(first)),
                          [k+".txt.gz" for k in first], 128)

    def test_prior(self):
        names = [s.key(n, k, 98) for n, k in s.cases(98)]
        runs = {k: dict(archived_sha256=k+"a", output_sha256=k+"o") for k in names}
        meta = dict(revision="a"*40, binaries={"sheet-force": "b"*64}, runs=runs)
        report = dict(through=98, passed=True, prior_sha256=None, revision="a"*40, binary="b"*64, cases=runs)
        s.prior(report, meta, 98, None)
        changed = copy.deepcopy(report)
        changed["cases"][names[0]]["output_sha256"] = "other"
        missing = dict(report, cases={k: runs[k] for k in names[1:]})
        for bad in (dict(report, passed=False), dict(report, binary="c"*64), changed, missing):
            self.assertRaises(ValueError, s.prior, bad, meta, 98, None)
        self.assertRaises(ValueError, s.prior, report, meta, 98, "0"*64)


if __name__ == "__main__":
    unittest.main()
