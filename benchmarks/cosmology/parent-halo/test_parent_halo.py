"""Run one method per REANA workflow after the compile preflight."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from parent_halo import Catalogue, Mapping, Particle, compare, geometry, particles


def p(i, m, x, group=0, level="uniform"):
    return Particle(i, m, (x, 0., 0.), group, level)


def cat(rows, keep=1):
    return Catalogue(rows, 16., keep)


class Parent(unittest.TestCase):
    def test_split_ids(self):
        a = cat([p(2, 4, 0), p(7, 2, 1, 1)])
        b = cat([p(11, 3, 0), p(12, 1, 1, 1), p(13, 2, 2)])
        m = Mapping(a, b, [(2, 11, 3), (2, 12, 1), (7, 13, 2)])
        row = m.forward[2]
        self.assertEqual((row["best"], row["second"], row["gap"]), (11, 1, 2))
        best = row["candidates"][0]
        self.assertEqual((best["shared"], best["lost"], best["gained"]), (3, 1, 2))
        self.assertEqual((best["source_fraction"], best["target_fraction"]), (.75, .6))
        self.assertTrue(row["unique_reciprocal"])
        self.assertFalse(m.forward[7]["reciprocal"])
        self.assertEqual(m.reverse[11]["dominated"], [2, 7])

    def test_aggregate_trace(self):
        a = cat([p(2, 4, 0), p(7, 2, 1)])
        b = cat([p(11, 5, 0), p(12, 1, 1, 1)])
        m = Mapping(a, b, [(2, 11, 3), (2, 12, 1), (7, 11, 2)])
        m.initial([p(7, 2, .5), p(2, 4, 15.5)])
        trace = m.target(2)["child"]["fof_trace"]
        self.assertEqual(trace["initial"], [(2, 3.), (7, 2.)])
        self.assertEqual(trace["bounds"][0], dict(start=15.5, width=1., wraps=True))
        self.assertAlmostEqual(trace["centre"][0], 15.9)

    def test_contamination(self):
        a = cat([p(1, 2, 15), p(2, 2, 1), p(3, 6, 2, 1)])
        b = cat([p(81, 2, 15, 0, "fine"), p(83, 6, 2, 1, "coarse"), p(82, 2, 1, 0, "fine")])
        r = compare(a, b, a.rows.values(), [(1, 81, 2), (2, 82, 2), (3, 83, 6)], [1])
        target = r["targets"][0]
        self.assertEqual(target["parent"]["halo"]["centre"], [0., 0., 0.])
        self.assertIsNone(target["parent"]["halo"]["fof"]["coarse"])
        c = target["child"]
        self.assertEqual(c["halo"]["r90"], 1.)
        self.assertEqual(c["halo"]["fof"]["mass"], 4.)
        half, one, two = c["spheres"]
        self.assertIsNone(half["coarse"]["mass_fraction"])
        self.assertEqual(one["count"], 2)
        self.assertEqual(two["mass"], 10.)
        self.assertEqual(two["coarse"], dict(count=1, mass=6., count_fraction=1/3, mass_fraction=.6))

    def test_weighted_radius(self):
        a = cat([p(9, 1, 10), p(7, 9, 5)])
        halo = a.halo(7)
        self.assertEqual((halo["centre"][0], halo["r90"]), (5.5, .5))
        self.assertFalse(halo["wide"])
        arc = geometry([((0., 0., 0.), 1), ((8., 1., 1.), 1)], 16.)
        self.assertTrue(arc["wide"])
        self.assertEqual(arc["bounds"][0]["start"], 0.)
        self.assertEqual(arc["volume"], 8.)

    def test_ties(self):
        a = cat([p(8, 2, 0)])
        b = cat([p(8, 1, 1), p(2, 1, 2, 2)])
        m = Mapping(a, b, [(8, 8, 1), (8, 2, 1)])
        row = m.forward[8]
        self.assertEqual((row["best"], row["ties"], row["gap"]), (2, 2, 0))
        self.assertEqual(row["dominated"], [2, 8])
        self.assertTrue(row["reciprocal"])
        self.assertFalse(row["unique_reciprocal"])
        self.assertFalse(m.reverse[2]["unique_reciprocal"])
        self.assertEqual(m.reverse[2]["dominated"], [])

    def test_underflow(self):
        a = cat([p(1, 4, 0), p(2, 1, 1)], 2)
        b = cat([p(1, 4, 0), p(2, 1, 1, 1)], 2)
        r = Mapping(a, b, [(1, 1, 4), (2, 2, 1)]).forward[1]
        self.assertFalse(r["reciprocal"])
        self.assertFalse(r["candidates"][0]["retained"])

    def test_incomplete_mapping(self):
        a = cat([p(1, 1, 1), p(2, 2, 2)])
        for rows in ([], [(1, 1, 1)], [(1, 1, 1), (2, 1, 2)], [(1, 1, 1), (2, 2, 3)],
                     [(1, 1, .5), (1, 1, .5), (2, 2, 2)], [(1, 9, 1)], [(1, 1, float("nan"))],
                     [(1, 1, 1), (2, 2, -2)], [(1, 2, 1), (2, 1, 2)]):
            with self.assertRaises(ValueError):
                Mapping(a, a, rows)

    def test_invalid_catalogue(self):
        for rows in ([p(1, 1, 0), p(1, 1, 1)], [p(1, 0, 0)], [p(1, 1, 16)], [p(-1, 1, 0)],
                     [p(1, 1, 0, 1, "low")], [p(1, 1, 0), p(2, 1, 1, 1, "fine")],
                     [p(1, 1, float("nan"))], [p(2**64, 1, 0)], []):
            with self.assertRaises(ValueError):
                cat(rows)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"bad.csv"
            f.write_text("id,mass,x,y,z,group,level\n1,2,3,4\n")
            with self.assertRaises(ValueError):
                list(particles(f))

    def test_initial_inventory(self):
        a = cat([p(5, 2, 0)])
        m = Mapping(a, a, [(5, 5, 2)])
        for rows in ([p(4, 2, 0)], [p(5, 1, 0)]):
            with self.assertRaises(ValueError):
                m.initial(rows)
        with self.assertRaises(ValueError):
            m.target(5)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            a, b, i, m = [Path(d)/k for k in ("parent", "child", "initial", "map")]
            header = "id,mass,x,y,z,group,level\n"
            a.write_text(header+"1,4,0,0,0,5,uniform\n")
            b.write_text(header+"11,3,0,0,0,6,coarse\n12,1,1,1,1,6,fine\n")
            i.write_text("id,mass,x,y,z\n1,4,8,7,6\n")
            m.write_text("parent,child,mass\n1,11,3\n1,12,1\n")
            data = subprocess.check_output([sys.executable, "-B", "parent_halo.py", a, b, i, m,
                                            "--targets", "1", "--box", "16", "--cutoff", "1"])
            row = json.loads(data)["targets"][0]
            self.assertEqual(row["child"]["halo"]["fof"]["coarse"]["mass_fraction"], .75)
            self.assertEqual(row["child"]["fof_trace"]["initial"], [[1, 4.]])


if __name__ == "__main__":
    unittest.main()
