"""Independent group, attachment and native page controls."""
from hashlib import sha256
from random import Random
from struct import pack
import unittest

import cosmic_groups as g


def fixture(dark, stars=(), gas=(), bh=()):
    def rows(points):
        return [(i+1., (v, 0., 0.)) for i, v in enumerate(points)]
    return dict(dark=rows(dark), stars=rows(stars), gas=rows(gas), bh=rows(bh))


def binary(writers=3, wrong_id=False):
    # A small C3part01 header. Two gas cells, four dark particles, four stars.
    header = pack("<8s2d8s", b"C3part01", 0., 0., b"C3star01")
    header += pack("<13d2Q", *([1.]*9+[.5, 1., 1., 1.]), 32, 4)+bytes(32)
    header += pack("<4Q", writers, 2, 4, 4)
    header += pack("<11d3Q", .25, .1, 0., 0., 0., 10., *([0.]*5), 1, 1, 0)
    header += pack("<34d", *([1.]*34))
    header = header.ljust(2016, b"\0")
    key = sha256(header).digest()
    out = bytearray(header+key)

    def page(chunk):
        if chunk:
            digest = sha256(key+pack("<Q", len(out))+chunk).digest()
            out.extend(chunk+digest)

    page(pack("<14d", 3., 1., 2., 4., *([1.]*10))*2)
    for r in range(writers):
        page(b"".join(pack("<7d", 5., i, 0., 0., 0., 0., 0.)
                      for i in range(4*r//writers, 4*(r+1)//writers)))
    for r in range(writers):
        page(b"".join(pack("<3Q11d", 6+i+int(wrong_id), i % 2, 1, .2, 1., 2.+i, 0.,
                           0., 3.-i, 0., 0., 0., 0., 0.) for i in range(r, 4, writers)))
    return bytes(out)


class Groups(unittest.TestCase):
    def test_periodic_transitive(self):
        bodies = fixture([9.5, .5, 1.5, 4., 4.25, 4.75, 6., 7.], [.25], [9.75], [8.75])
        out = g.catalogue(bodies, 10., 3)
        self.assertEqual(out["link_mpc_h"], 1.)
        first, second = out["groups"]
        self.assertEqual(first["mass"], dict(dark=6., gas=1., stars=1., bh=1.))
        self.assertEqual(first["stellar_fraction"], 1/9)
        self.assertEqual(second["mass"]["dark"], 15.)
        self.assertEqual(second["stellar_fraction"], 0.)
        self.assertEqual(out["unresolved"]["count"]["dark"], 2)

    def test_tie_unresolved_and_outside(self):
        out = g.catalogue(fixture([0., 9.875, 2., 4., 4.25, 4.5, 4.75, 7.],
                                  [1., 1.25, 5.875]), 10., 2)
        self.assertEqual(out["groups"][0]["mass"]["stars"], 1.)
        self.assertEqual(out["unresolved"]["mass"]["stars"], 2.)
        self.assertEqual(out["outside"]["mass"]["stars"], 3.)
        self.assertEqual(len(out["groups"]), 2)

    def test_default_cut(self):
        rows = fixture([1.]*63+[7.]*64)
        out = g.catalogue(rows, 10.)
        self.assertEqual(out["retained_dark"], 64)
        self.assertEqual([v["leader_dark_row"] for v in out["groups"]], [63])
        self.assertEqual(out["unresolved"]["count"]["dark"], 63)

    def test_all_pairs(self):
        rng = Random(158)
        def position(i):
            return tuple((rng.uniform(-.06, .06)+i % 3/3) % 1 for _ in range(3))
        pts = [position(i) for i in range(191)]
        search = g.Neighbors([(1., p) for p in pts], 1.)
        ref = list(range(len(pts)))
        for i, p in enumerate(pts):
            close = set()
            for j, q in enumerate(pts):
                d2 = sum((x-y-round(x-y))**2 for x, y in zip(p, q))
                if d2 <= .04/len(pts)**(2/3):
                    close.add(j)
                    a, b = sorted((ref[i], ref[j]))
                    if a != b:
                        ref = [a if k == b else k for k in ref]
            self.assertEqual({j for _, j in search.near(p)}, close)
        self.assertEqual(search.labels, ref)

    def test_writer_layouts(self):
        reference = g.measure(binary(1), 1)
        for writers in (2, 3, 5, 16):
            raw = binary(writers)
            meta, rows = g.snapshot(raw)
            self.assertEqual(meta["ranks"], writers)
            self.assertEqual([p[1][0] for p in rows["stars"]], [3., 2., 1., 0.])
            self.assertEqual(g.measure(raw, 1)["groups"], reference["groups"])
        self.assertEqual(reference["all_rows"]["mass"]["stars"], 14.*2.e10)

    def test_digest_and_extent(self):
        raw = binary()
        for i in (0, 2047, 2050, 2303, -1):
            data = bytearray(raw)
            data[i] ^= 1
            with self.assertRaises(ValueError):
                g.snapshot(data)
        for data in (raw[:-1], raw+b"\0", binary(wrong_id=True)):
            with self.assertRaises(ValueError):
                g.snapshot(data)

    def test_bad_positions_and_cuts(self):
        for x in (-1., 10., float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                g.catalogue(fixture([x]), 10.)
            with self.assertRaises(ValueError):
                g.catalogue(fixture([1.], [x]), 10.)
        for rows, minimum in (([], 1), ([0.], 0), ([0.], -3)):
            with self.assertRaises(ValueError):
                g.catalogue(fixture(rows), 10., minimum)


if __name__ == "__main__":
    unittest.main()
