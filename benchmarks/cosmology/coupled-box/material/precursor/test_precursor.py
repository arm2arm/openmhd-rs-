"""Small independent controls for precursor receipts, sampling and restrictions."""
import gzip
from hashlib import sha256
from types import SimpleNamespace
import unittest

import precursor as p
import material as m


class Precursor(unittest.TestCase):
    def test_receipt(self):
        raw = b"END 96\n"
        fixed = gzip.compress(raw[:-1], mtime=0)
        binary = "a"*64
        job = dict(args=["timeout", "1800", "./solver", "precursor", "16", "384", "48"],
                   cpu=1, threads=1, memory="2Gi", inputs={"solver": binary},
                   trailing_lfs_removed=1, compression="gzip", return_code=0,
                   archived_sha256=sha256(fixed).hexdigest(), output_sha256=sha256(raw).hexdigest())
        self.assertEqual(p.packet(fixed, job, binary, 16, 384, 48), raw)
        for changes in (dict(args=job["args"][2:]), dict(memory="1Gi"), dict(threads=4),
                        dict(return_code=1), dict(inputs={"solver": "f"*64}), dict(compression="plain"),
                        dict(archived_sha256="b"*64), dict(trailing_lfs_removed=0)):
            with self.assertRaises(ValueError):
                p.packet(fixed, dict(job, **changes), binary, 16, 384, 48)
        short = dict(job, args=["./solver", "material", "16", "384"])
        self.assertEqual(p.packet(fixed, short, binary, 16, 384, 1), raw)
        with self.assertRaises(ValueError):
            p.packet(fixed, short, binary, 16, 384, 98)

    def test_prefix(self):
        body = b"INITIAL 0 1\nSTATE 0 0.25\nSTEP 1 1\nSTATE 1 0.3\n"
        short = b"MATERIAL_V1 16 192 1 x y z\n"+body+b"END 1\n"
        long = b"MATERIAL_V1 16 192 48 x y z\n"+body+b"STEP 2 0.3\nEND 48\n"
        self.assertEqual(p.prefix(short, long, 16, 192, 1, 48), sha256(body).hexdigest())
        for damaged in (long.replace(b"x y z", b"x y w"), long.replace(b" 0.25", b" 0.250"),
                        long.replace(b"STEP 2", b"STEP 3"), long.replace(b" 48 ", b" 96 "),
                        long.replace(b"END 48", b"END 98"), long+b"\n"):
            with self.assertRaises(ValueError):
                p.prefix(short, damaged, 16, 192, 1, 48)

    def test_compression(self):
        # q_1 − q_2 = 3, width 1/4, local sound speed 2, γ = 5/3.
        gas = [SimpleNamespace(x=i/4, h=.25, m=.25, p=4/m.GAMMA, q=q)
               for i, q in enumerate([0., 2., -1., .5])]
        dm = [SimpleNamespace(x=x) for x in (.125, .375, .5, .875)]
        state = SimpleNamespace(gas=gas, dm=dm)
        measure = p.compression(state)
        self.assertEqual(measure["central_density"], 1.)
        self.assertEqual(measure["central_pressure"], 4/m.GAMMA)
        self.assertEqual(measure["central_width"], .5)
        self.assertEqual(measure["dm_min_spacing"], .125)
        self.assertEqual(measure["max_jump_over_sound"], 1.5)
        self.assertEqual(measure["max_compression_rate"], 12.)
        self.assertEqual(measure["jump_i"], 1)
        for u in gas:
            u.q += 4.
        self.assertEqual(measure, p.compression(state))
        dm[1].x = dm[2].x
        with self.assertRaises(ValueError):
            p.compression(state)

    def test_adiabat(self):
        def gas(ratio):
            return SimpleNamespace(m=1., h=.5, p=ratio*m.K0*2**m.GAMMA)
        uniform = [gas(1.)]*2
        self.assertTrue(p.adiabat(uniform, 1.)["isentropic"])
        self.assertAlmostEqual(p.adiabat(uniform, 1.)["entropy_integral"], 0.)
        # A tiny hot cell and a tiny cold cell need not disturb the total.
        for sign in (-1, 1):
            self.assertFalse(p.adiabat([gas(1.+sign*2e-10), gas(1.)], 1.)["isentropic"])
            self.assertFalse(p.adiabat(uniform, 1.+sign*2e-10)["isentropic"])
        self.assertFalse(p.adiabat([gas(.99), gas(1.01)], 1.)["isentropic"])

    def test_support(self):
        def case(widths):
            x = 0.
            gas = []
            for h in widths:
                gas.append(SimpleNamespace(x=x, h=h, m=m.GAS/len(widths)))
                x += h
            return dict(final=dict(a=.3), support16=p.support(gas))
        old = case([1/16]*16)
        # Displace a shared face while leaving material masses unchanged.
        new = case([1/64]*2+[3/64]*2+[1/32]*28)
        change = p.difference(old, new)
        self.assertEqual(change["density_peak_i"], 0)
        self.assertAlmostEqual(change["density"][0], m.GAS)
        self.assertAlmostEqual(change["density"][1], -m.GAS/3)
        self.assertEqual(change["width"][:2], [-1/32, 1/32])
        self.assertAlmostEqual(change["density_mean_abs"], m.GAS/12)
        with self.assertRaises(ValueError):
            p.difference(old, dict(new, final=dict(a=.31)))
        new["support16"]["mass"][0] *= 2.
        with self.assertRaises(ValueError):
            p.difference(old, new)


if __name__ == "__main__":
    unittest.main()
