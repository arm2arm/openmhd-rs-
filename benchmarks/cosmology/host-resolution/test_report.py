"""End-to-end reduction controls on manufactured censuses."""

import unittest
from report import context, population


def fixture():
    def snapshot(side, a, sizes):
        hosts = [dict(n=n, row=i, r90=.1,
                      sample=dict(cells=0, above=0, effective=0., across=None))
                 for i, n in enumerate(sizes)]
        return dict(side=side, a=a, code="mock", dm=(64/side)**3, retained_from=64,
                    hosts=hosts, max_density=.5, above=0)
    return dict(code="mock", threshold=1., snapshots=[
        snapshot(32, 1., [64, 100, 101]),
        *(snapshot(64, j/12, []) for j in range(1, 12)),
        snapshot(64, 1., [64, 100, 512, 799, 800, 801])])


class Census(unittest.TestCase):
    def test_population(self):
        record = population(fixture())
        tests = record["comparisons"]["100"]
        self.assertEqual([x["count"] for x in tests["native"]], [2, 5])
        self.assertEqual([x["count"] for x in tests["nominal"]], [2, 2])
        self.assertEqual(tests["strict_counts"], [2, 2])
        self.assertEqual(tests["finer_only_interval"], 3)
        common = tests["nominal"][1]
        self.assertEqual(common["empty"], 2)
        self.assertEqual(common["retained_mass_share"], 1601/3076)
        self.assertIsNone(common["median_radius_in_cells"])
        self.assertEqual(record["history"][1]["counts"]["64"], 0)

    def test_wrong_series(self):
        for kwargs in (dict(a=.5), dict(code="other"), dict(dm=8.), dict(side=128)):
            x = fixture()
            x["snapshots"][-1].update(kwargs)
            with self.assertRaises(ValueError):
                population(x)

    def test_partition(self):
        x = dict(edges=[64, 128, 256, 512, 1024, 2048, 4096], mass=1.,
                 catalogues=dict(coarse=[[128, 0., 0., 0.], [256, 50., 50., 50.]]),
                 epochs=[dict(a=1., counts={"eps020-coarse": [0, 1, 1, 0, 0, 0, 0]})])
        table = context(x)["groups"]["coarse"]
        self.assertEqual(table["128"]["tiles"][0][0], 1)
        self.assertEqual(table["256"]["tiles"][0][-1], 1)
        x["catalogues"]["coarse"][0][0] = 127
        with self.assertRaises(ValueError):
            context(x)


if __name__ == "__main__":
    unittest.main()
