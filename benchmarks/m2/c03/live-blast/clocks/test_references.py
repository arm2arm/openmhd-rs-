"""Small, archive-independent controls for the blast reference comparison."""
import gzip
import io
import json
import tarfile
import unittest

import references as r


def archive(names):
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w:gz") as writer:
        for name in names:
            header = tarfile.TarInfo(name)
            header.size = 3
            writer.addfile(header, io.BytesIO(b"abc"))
    data = payload.getvalue()
    record = dict(r.pin(data), members={"table": r.pin(b"abc")})
    manifest = json.dumps({"archive": record}).encode()
    return manifest, data, r.pin(manifest)["sha256"]


def norm(left, right):
    return {"magnetic_vector": abs(left-right)}


class References(unittest.TestCase):
    def test_members(self):
        manifest, data, digest = archive(["table"])
        self.assertEqual(r.members(manifest, data, digest), {"table": b"abc"})
        self.assertRaises(ValueError, r.members, manifest+b" ", data, digest)
        self.assertRaises(ValueError, r.members, manifest, data+b" ", digest)
        for entries in ([], ["other"], ["table", "table"]):
            self.assertRaises(ValueError, r.members, *archive(entries))

    def test_tables(self):
        files, native = {}, dict(snapshots={}, tables={})
        for i, key in enumerate(("initial", "endpoint")):
            raw = key.encode()
            blob = gzip.compress(raw)
            files["tables/"+key+".tab.gz"] = blob
            native["snapshots"][key] = dict(time=.02*i, cycle=35*i,
                                            table=r.pin(raw), compressed_table=r.pin(blob))
            native["tables"][f"c03.block0.initial.{i:05}.tab"] = r.pin(raw)
        args = (files, "tables/", native)
        self.assertEqual(r.tables(*args, 35, b"initial"), [b"initial", b"endpoint"])
        self.assertRaises(ValueError, r.tables, *args, 35, b"other")
        self.assertRaises(ValueError, r.tables, *args, 70, None)
        native["snapshots"]["endpoint"]["table"] = r.pin(b"changed")
        self.assertRaises(ValueError, r.tables, *args, 35, None)

    def test_budget(self):
        r.budget([1e-10]*5, 1., 1.)
        for bad in ([0.]*4, [0.]*4+[1.1e-10], [float("nan")]*5, [-1e-15]*5):
            self.assertRaises(ValueError, r.budget, bad, 1., 1.)
        for response, pressure in ((0., 1.), (1., 3.469446951953614e-18), (1., float("inf"))):
            self.assertRaises(ValueError, r.budget, [0.]*5, response, pressure)

    def test_inventory(self):
        self.assertEqual([x[3:] for x in r.inventory(8).values()], [(70, 2), (35, 2), (34, 1)])
        self.assertEqual([x[3:] for x in r.inventory(16).values()], [(149, 2), (75, 2)])
        for n in (16., 32, 64):
            self.assertRaises(ValueError, r.inventory, n)
        grids = dict(fixed=0., planes=1., boost=1.)
        refs = {r.ORIGINAL: 2., r.LINEAR: 3.}
        self.assertRaises(ValueError, r.report, 8, grids, refs, norm)
        self.assertRaises(ValueError, r.report, 16, grids, {**refs, r.DONOR: 2.}, norm)
        self.assertRaises(ValueError, r.report, 16, {"fixed": 0.}, refs, norm)

    def test_motion(self):
        grids = dict(fixed=0., planes=1., boost=1.)
        refs = {r.ORIGINAL: 2., r.LINEAR: 0., r.DONOR: .5}
        result = r.report(8, grids, refs, norm)
        self.assertTrue(result["passed"])
        self.assertEqual(result["rust_l1"]["planes_minus_fixed"], norm(1., 0.))
        self.assertEqual(result["ct_l1"]["linear_clock"], norm(0., 2.))
        self.assertEqual(result["ct_l1"]["reconstruction"], norm(.5, 0.))
        a, b, c = [result["cases"][label] for label in refs]
        self.assertEqual([row["magnetic_sign"] for row in (a, b, c)], [-1, 1, 0])
        self.assertEqual(a["planes_minus_fixed"]["magnetic_vector"], -1.)
        self.assertEqual(a["magnetic_reduction_percent"], 50.)
        self.assertIsNone(b["magnetic_reduction_percent"])
        self.assertEqual(c["magnetic_reduction_percent"], 0.)

    def test_triangle(self):
        grids = dict(fixed=0., planes=1., boost=1.)
        refs = {r.ORIGINAL: 2., r.LINEAR: 3.}

        def changed(pair, error):
            def metric(a, b):
                return {"magnetic_vector": abs(a-b)-(error if (a, b) == pair else 0.)}
            return r.report(16, grids, refs, metric)

        for pair in ((1., 0.), (3., 2.)):
            self.assertTrue(changed(pair, 5e-12)["passed"])
            result = changed(pair, 2e-11)
            self.assertFalse(result["passed"])
            self.assertIn("motion triangle" if pair[0] == 1. else "CT triangle", result["failed"][0])


if __name__ == "__main__":
    unittest.main()
