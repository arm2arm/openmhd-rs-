"""Flat, standard-library controls for the spatial refinement reader."""
import gzip
from hashlib import sha256
import unittest

import refine as r
from refine import front, m


def manifest(through):
    jobs = {k: dict(args=[], output_sha256="b"*64, archived_sha256="c"*64)
            for e in r.ENDS if e <= through for k in r.names(e)}
    return dict(runs=jobs, binaries={"sheet-force": "f"*64}, revision="a"*40, profile="release",
                lto="off", codegen_units=16)


def raw(mode, end, extra=b""):
    count = 2*end
    return (r.TAGS[mode]+f" 128 384 {count} model\ninitial\nSTEP 1 data\n".encode()
            +extra+f"END {count}\n".encode())


def uniform(n, k=1.):
    rho, p = m.GAS, k*m.K0*m.GAS**m.GAMMA
    heat = p/(m.GAMMA-1)
    gas = [m.Gas(i/n, 2., 1/n, rho/n, rho, p, k*m.K0, heat/n, 2*rho/n, 0., 0., 0., 0.)
           for i in range(n)]
    return m.State(.25, 0., 2*rho, 0., heat, 0., 0., gas, [])


class Refinement(unittest.TestCase):
    def test_release_inventory(self):
        for end, size in ((98, 4), (128, 6), (192, 8)):
            meta = manifest(end)
            files = [k+".txt.gz" for k in meta["runs"]]
            self.assertEqual(len(files), size)
            self.assertEqual(r.inventory(meta, files, 98), "f"*64)
            self.assertEqual(r.inventory(meta, files, end), "f"*64)
            with self.assertRaises(ValueError):
                r.inventory(meta, files[:-1], end)
            del meta["runs"]["refine-smooth-128-768-98"]
            with self.assertRaises(ValueError):
                r.inventory(meta, [k+".txt.gz" for k in meta["runs"]], end)
        for args in (("smooth", 768, 128), ("stream", 384, 98), ("relaxed", 192, 192)):
            with self.assertRaises(ValueError):
                r.key(*args)

    def test_compressed_identity(self):
        body = raw("relaxed", 98)
        packed = gzip.compress(body[:-1])
        binary = "a"*64
        job = dict(args=["timeout", "1800", "./solver", "refine", "relaxed", "128", "384", "98"],
                   inputs={"solver": binary}, return_code=0, compression="gzip", threads=1,
                   cpu=1, memory="2Gi", resources=["x86_64", "1", "max 100000", "2147483648"],
                   trailing_lfs_removed=1, archived_sha256=sha256(packed).hexdigest(),
                   output_sha256=sha256(body).hexdigest())
        self.assertEqual(r.packet(packed, job, binary, "relaxed", 384, 98), body)
        for field, value in (("args", job["args"][:-2]+["768", "98"]), ("inputs", {"solver": "b"*64}),
                             ("return_code", False), ("cpu", 2), ("archived_sha256", "d"*64),
                             ("output_sha256", "e"*64), ("trailing_lfs_removed", 0)):
            with self.assertRaises(ValueError):
                r.packet(packed, dict(job, **{field: value}), binary, "relaxed", 384, 98)
        with self.assertRaises(ValueError):
            r.packet(packed, job, binary, "smooth", 384, 98)

    def test_prefix_and_opening(self):
        before, smooth = raw("relaxed", 98), raw("smooth", 98)
        after = raw("relaxed", 128, b"STEP 197 data\n")
        self.assertEqual(r.c.opening(smooth, after, 128, 384, 128), sha256(b"initial\n").hexdigest())
        self.assertEqual(r.c.prefix(before, after, 128, 384, 98, 128),
                         sha256(b"initial\nSTEP 1 data\n").hexdigest())
        with self.assertRaises(ValueError):
            r.c.opening(smooth, after.replace(b"initial", b"changed"), 128, 384, 128)
        for wrong in (after.replace(b"197", b"198"), after.replace(b"data", b"changed")):
            with self.assertRaises(ValueError):
                r.c.prefix(before, wrong, 128, 384, 98, 128)

    def test_prior_release(self):
        meta = manifest(128)
        cases = {}
        for mode in r.MODES[98]:
            for clock in r.CLOCKS:
                name = r.key(mode, clock, 98)
                steps = 98*clock//192
                cases[name] = dict(meta["runs"][name], mode=mode, n=128, clock=clock, end=98,
                                   passed=True, steps=steps, boundaries=steps+1)
        report = dict(through=98, passed=True, binary="f"*64, revision="a"*40, cases=cases, prior_sha256=None)
        r.prior(report, meta, 98, None)
        for k, v in (("prior_sha256", "a"*64), ("binary", "a"*64), ("passed", False), ("cases", {})):
            with self.assertRaises(ValueError):
                r.prior(dict(report, **{k: v}), meta, 98, None)
        for k, v in (("boundaries", 1), ("clock", 192), ("passed", False), ("output_sha256", "a"*64)):
            with self.assertRaises(ValueError):
                r.prior(dict(report, cases={**cases, name: dict(cases[name], **{k: v})}), meta, 98, None)

    def test_material_restriction(self):
        a, b = uniform(64), uniform(128)
        old, fine = r.restrict(a, 16), r.restrict(b, 16)
        self.assertEqual(old, fine)
        self.assertEqual(fine["q"], [2.]*16)
        self.assertEqual(fine["density"], [m.GAS]*16)
        self.assertAlmostEqual(sum(fine["kinetic"]), 2*m.GAS)
        with self.assertRaises(ValueError):
            r.restrict(a, 13)
        b.gas[0] = b.gas[0]._replace(h=.01)
        with self.assertRaises(ValueError):
            r.restrict(b, 16)

    def test_front_and_trajectory(self):
        cells = []
        for i in range(16):
            mid = 4 <= i < 12
            rho, p = (16/7, 57/20) if mid else (1., 3/5)
            q = 0. if mid else (9/8 if i < 8 else -9/8)
            cells.append(front.Cell(i/16, (i+1)/16, rho, p, p/rho**m.GAMMA, q))
        first = {s: r.candidate(cells, sign) for s, sign in front.SIDES}
        second = {s: dict(first[s], x=first[s]["x"]-sign/128) for s, sign in front.SIDES}
        result = r.trajectory([dict(step=1, a=.42, **first), dict(step=2, a=.44, **second)], .43)
        self.assertEqual(result["simultaneous_steps"], [1, 2])
        for side, sign in front.SIDES:
            self.assertEqual(result["after_reversal"][side], {"overlap": 1})
            self.assertEqual(result["segments"][side][0]["outward_change"], -1/128)
            null = r.candidate([v._replace(p=1.) for v in cells], sign)
            self.assertEqual(null["joint"], "no_drop")

    def test_thermal_excess(self):
        a, b = uniform(128), uniform(128, 1.25)
        result = r.thermal(a, b)
        self.assertAlmostEqual(result["excess_over_reversible"], .25)
        self.assertAlmostEqual(result["thermal_ratio"], 1.25)
        self.assertAlmostEqual(result["relative_central_pressure"], .25)
        self.assertEqual(result["relative_central_density"], 0.)
        with self.assertRaises(ValueError):
            r.thermal(a, b._replace(a=.26))
        with self.assertRaises(ValueError):
            r.thermal(a, uniform(64))


if __name__ == "__main__":
    unittest.main()
