"""Small independent controls for the C2 gas-site reader."""
import copy
import gzip
from hashlib import sha256
import math
from pathlib import Path
import tempfile
import unittest

import compare_sites as c


def sample(level=0):
    header = f"SITE policy=fresh level={level} count={2592*8**level} payload=500 sha=" + "a"*64
    rows = [f"ACC species={s} id={i} x=1 y=0 z=-1" for s in ("gas", "dm") for i in range(27)]
    return ("\n".join([header, *rows])+"\n").encode()


class Sites(unittest.TestCase):
    def test_metrics(self):
        field = {s: [dict(x=3., y=4., z=0.), dict(x=0., y=0., z=0.)] for s in c.v.SPECIES}
        ref = {s: [dict(x=0., y=0., z=0.)]*2 for s in c.v.SPECIES}
        bodies = {s: [dict(mass=1.), dict(mass=3.)] for s in c.v.SPECIES}
        result = c.acceleration(field, ref, bodies)
        self.assertEqual(result["gas"]["maximum"], 5.)
        self.assertAlmostEqual(result["dm"]["rms"], 5/math.sqrt(2))
        self.assertEqual(result["gas"]["weighted_rms"], 2.5)
        with self.assertRaises(ValueError):
            c.net(field, bodies)
        field["dm"][0] = dict(x=-3., y=-4., z=0.)
        self.assertEqual(c.net(field, bodies), 0.)

    def test_kick_bound(self):
        # The largest single error alternates owners. The bound sums on
        # each fixed ID before taking the maximum, so the answer is not 12.
        ledger = {s: [[] for _ in range(27)] for s in c.v.SPECIES}
        bodies = {s: [dict(mass=1.)]*27 for s in c.v.SPECIES}
        ref = {s: [dict(x=0., y=0., z=0.)]*27 for s in c.v.SPECIES}
        for i in range(8):
            field = copy.deepcopy(ref)
            field["gas"][i % 2] = dict(x=2., y=0., z=0.)
            c.acceleration(field, ref, bodies, (.5 if i % 2 else 1., ledger))
        bound = c.kick_bound(ledger)
        self.assertEqual(bound["gas"], dict(id=0, maximum=8.))
        self.assertEqual(bound["dm"]["maximum"], 0.)
        ledger["dm"][26].pop()
        with self.assertRaises(ValueError):
            c.kick_bound(ledger)

    def test_sampling(self):
        def row(i, side):
            data = {c.label((p, level)): {s: dict(weighted_rms=3.-level) for s in c.v.SPECIES}
                    for p, level in c.SAMPLES}
            return dict(i=i, side=side, samples=data)
        rows = [row(i, side) for i in range(1, 5) for side in ("open", "close")]
        rows[0]["samples"]["retained-2"]["gas"]["weighted_rms"] = 4.
        result = c.sampling(rows)
        self.assertTrue(result["passed"])
        self.assertEqual(len(result["nondecreasing"]["retained"]), 1)
        rows[-1]["samples"]["fresh-1"]["dm"]["weighted_rms"] = 3.
        failure = c.sampling(rows)
        self.assertFalse(failure["passed"])
        self.assertEqual(failure["nondecreasing"]["fresh"][0]["from_level"], 0)
        with self.assertRaises(ValueError):
            c.sampling(rows[:-1])
        del rows[1]["samples"]["fresh-1"]
        with self.assertRaises(ValueError):
            c.sampling(rows)

    def test_records(self):
        data = sample(2)
        key = ("fresh", 2)
        header, field = c.Records(data).site(key)
        self.assertEqual(header["count"], 165888)
        self.assertEqual(c.v.vector(field["dm"][-1]), (1., 0., -1.))
        for bad in (data.replace(b"fresh", b"retained"), data.replace(b"165888", b"2592"),
                    data.replace(b"500", b"67108865"), data.replace(b"a"*64, b"a"*63),
                    data.replace(b"id=2 ", b"id=3 "), data.replace(b"z=-1", b"z=nan"),
                    data.rsplit(b"ACC", 1)[0]):
            with self.assertRaises(ValueError):
                c.Records(bad).site(key)

    def test_continuity(self):
        one = {"fresh-0": c.Records(sample()).site(("fresh", 0))}
        other = copy.deepcopy(one)
        c.continuity(one, other)
        other["fresh-0"][0]["sha"] = "b"*64
        with self.assertRaises(ValueError):
            c.continuity(one, other)
        other = copy.deepcopy(one)
        other["fresh-0"][1]["gas"][0]["x"] += 1e-14
        with self.assertRaises(ValueError):
            c.continuity(one, other)
        with self.assertRaises(ValueError):
            c.continuity(one, {})
        meta = dict.fromkeys(("nodes", "entries", "evaluations", "pm_energy", "diagonal",
                              "short_gas", "short_cross", "short_points", "u", "u_gas", "half_m_phi"), 0)
        actual = {s: [dict(row, phi=2.) for row in rows] for s, rows in one["fresh-0"][1].items()}
        base = copy.deepcopy(actual)
        base["dm"][0]["y"] = .01
        c.selected(("fresh", 0), (meta, base), one, (meta, actual))
        with self.assertRaises(ValueError):
            c.selected(c.BASE, (meta, base), one, (meta, actual))
        actual["gas"][0]["phi"] = 1.
        with self.assertRaises(ValueError):
            c.selected(("fresh", 0), (meta, base), one, (meta, actual))

    def test_receipts(self):
        binary = "b"*64
        data = b"site controls\n"
        packed = gzip.compress(data)
        run = dict(args=["timeout", "900", "./solver", "sites", "static", "retained", "1"],
                   cpu=1, threads=1, memory="2Gi", inputs={"solver": binary},
                   resources=["x86_64", "1", "max 100000", "2147483648"], compression="gzip",
                   trailing_lfs_removed=1, return_code=0, archived_sha256=sha256(packed).hexdigest(),
                   output_sha256=sha256(data+b"\n").hexdigest())
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory/"static-retained-1.txt.gz").write_bytes(packed)
            case = ("static", "retained", 1)
            self.assertEqual(c.receipt(directory, case, run, binary), data)
            for key, value in (("args", run["args"][:-1]+["2"]), ("output_sha256", "0"*64),
                               ("archived_sha256", "0"*64), ("threads", 2),
                               ("inputs", {"solver": "f"*64}), ("return_code", 1)):
                with self.assertRaises(ValueError):
                    c.receipt(directory, case, {**run, key: value}, binary)


if __name__ == "__main__":
    unittest.main()
