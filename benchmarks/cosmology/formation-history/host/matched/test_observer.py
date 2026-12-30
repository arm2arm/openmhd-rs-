"""Small independent REANA controls for the four archive reductions."""
from hashlib import sha256
from math import nextafter
from struct import pack
import unittest

from compare import allocate, continuity, cuts, eligibility, nearest
from cosmic_groups import Neighbors
from observe import Grid, assign, component, in_sphere, inventory
from records import Pages, THRESHOLD, LENGTH, MASS, cell


def point(x):
    return x, 0., 0.


def rows():
    return [(1., point(x)) for x in (1., 9., 16., 22., 28., 34., 40., 46.)]


class Control(unittest.TestCase):
    def test_components(self):
        points = rows()
        points[1] = (1., point(6.))
        index, grid = Neighbors(points, 50.), Grid(points, 5.)
        group = component(points, 1, index, grid)
        self.assertEqual(group["members"], [0, 1, 7])
        self.assertEqual(group["component_sizes"], [(1, 5), (3, 1)])
        self.assertFalse(group["native_eligible"])
        self.assertEqual(grid.labels()[2], 2)

    def test_assignment(self):
        dark = rows()
        bodies = dict(dark=dark, gas=[(3., point(5.), 1.), (1., point(0.), 2.)],
                      stars=[(1., point(9.))], bh=[(.5, point(49.))])
        group, tracers = assign(bodies, Neighbors(dark, 50.), Grid(dark, 5.), 0)
        self.assertEqual(group["count"], dict(gas=2, dark=2, stars=0, bh=1))
        self.assertEqual(group["gas_effective"], 1.6)
        self.assertEqual(group["dense_mass"], 1.)
        self.assertEqual(tracers["stars"][0]["leader"], 1)
        self.assertTrue(in_sphere(point(49.), point(1.), 2.))
        self.assertFalse(in_sphere(point(49.), point(1.), 1.9))

    def test_spatial(self):
        recipients = [(8, 8, point(.125)), (5, 5, point(49.875))]
        self.assertEqual(nearest(point(0.), recipients, .125)[:3], (5, 5, .125))
        self.assertIsNone(nearest(point(0.), recipients, .1)[0])
        def packet(side, data, members, label):
            return dict(a=.2, side=side, dm=1., field=dict(centre=point(0.), radius=3., dark=data),
                        group=dict(leader=label, members=members,
                                   inventory=dict(mass=dict(dark=len(members)))))
        left = packet(32, [(0, 0, point(0.)), (1, 0, point(1.))], [0, 1], 0)
        right = packet(64, recipients, [5], 5)
        result = allocate(left, right, .2)
        self.assertEqual(result["count"], dict(selected=1, other=0, missing=1))
        self.assertFalse(result["majority"])
        right["field"]["radius"] = .9
        with self.assertRaisesRegex(ValueError, "uncovered query"):
            allocate(left, right, .2)

    def test_time(self):
        def packet(a, members):
            return dict(side=64, a=a, dark_masses_sha256="same", group=dict(members=members))
        start = packet(.2, [0, 1, 2, 3])
        end = packet(.205, [2, 3, 4])
        self.assertFalse(continuity(start, end)["reciprocal_majority"])
        self.assertTrue(continuity(start, packet(.205, [0, 1, 2]))["reciprocal_majority"])
        end["side"] = 32
        with self.assertRaisesRegex(ValueError, "wrong trajectory"):
            continuity(start, end)

    def test_floors(self):
        self.assertEqual(cuts(8., 1.)["64"]["strict"], 512)
        limits = cuts(8., nextafter(1., 0.))["64"]
        self.assertEqual(limits["strict"], 513)
        group = dict(members=list(range(512)), component_sizes=[[63, 2], [64, 1], [512, 1]])
        sample = eligibility(group, limits)
        self.assertEqual(sample["native"]["groups"], 2)
        self.assertTrue(sample["nominal"]["selected"])
        self.assertFalse(sample["strict"]["selected"])

    def test_transfer(self):
        h = bytes(2016)
        key = sha256(h).digest()
        row = pack("<7d", 1., 2., 3., 4., 5., 6., 7.)
        raw = h+key+row+sha256(key+pack("<Q", 2048)+row).digest()
        good = Pages(raw)
        self.assertEqual(list(good.read("dark", "<7d", [1]))[0][3], 4.)
        self.assertEqual(good.cursor, len(raw))
        with self.assertRaisesRegex(ValueError, "header"):
            Pages(b"!"+raw[1:])
        for data in (raw[:-1], raw[:2048]+b"!"+raw[2049:]):
            with self.assertRaisesRegex(ValueError, "page"):
                list(Pages(data).read("dark", "<7d", [1]))

    def test_thermal(self):
        volume = MASS / (2*THRESHOLD*(.2*LENGTH)**3)
        row = cell(.2, point(3.), 1., point(2.), 3., volume)
        self.assertAlmostEqual(row[2], 2.)
        self.assertEqual(row[4], 1.)
        self.assertEqual(inventory(dict(gas=[], bh=[], stars=[], dark=[]))["dense_count"], 0)
        with self.assertRaisesRegex(ValueError, "heat"):
            cell(.2, point(3.), 1., point(2.), 2., volume)


if __name__ == "__main__":
    unittest.main()
